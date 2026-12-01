"""Pasa una sesión ya respondida a planta/elevación (PDF + DXF) y archiva el sitio."""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

_RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_RAIZ / "generador"))

from dibujar import Trazo, guardar_dxf, guardar_pdf
from lectura import pendientes

SITIOS = _RAIZ / "sitios"


def _clave_archivo(sesion: dict) -> str:
    raw = (sesion.get("cajetin") or {}).get("clave") or Path(sesion.get("archivo") or "PLANO").stem
    limpio = re.sub(r"[^\w.\-]+", "-", str(raw).strip(), flags=re.UNICODE).strip("-")
    return limpio or "PLANO"


def archivar_sitio(sesion: dict, carpeta_sesion: Path, salidas: dict) -> Path:
    """Copia croquis, sesión y exportaciones a sitios/<clave>/ para reeditar después."""
    clave = _clave_archivo(sesion)
    destino = SITIOS / clave
    destino.mkdir(parents=True, exist_ok=True)
    croquis = carpeta_sesion / "croquis.png"
    if croquis.is_file():
        shutil.copy2(croquis, destino / "croquis.png")
    (destino / "sesion.json").write_text(
        json.dumps(sesion, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    for nombre in salidas.values():
        if not nombre or not isinstance(nombre, str):
            continue
        origen = carpeta_sesion / nombre
        destino_f = destino / nombre
        if origen.is_file() and origen.resolve() != destino_f.resolve():
            shutil.copy2(origen, destino_f)
    (destino / "meta.json").write_text(
        json.dumps(
            {
                "clave": clave,
                "archivo_origen": sesion.get("archivo"),
                "sesion_id": sesion.get("id"),
                "salidas": salidas,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return destino


def altura_torre(sesion: dict, torre_id: str = "1") -> float | None:
    tid = str(torre_id or "1")
    if tid == "2":
        valor = _valor(sesion, "torre_altura_2")
    elif sesion.get("modo") == "croquis":
        valor = (sesion.get("lectura") or {}).get("torre_altura")
    else:
        valor = _valor(sesion, "torre_altura")
    try:
        altura = float(valor)
    except (TypeError, ValueError):
        return None
    return altura if altura > 0 else None


def listar_torres(sesion: dict) -> list[dict]:
    """Una o dos torres del sitio, con sus equipos de elevación."""
    from lectura import tiene_segunda_torre

    def _tipo_base_altura(n: str) -> tuple[str, float, float] | None:
        if n == "1":
            if sesion.get("modo") == "croquis":
                L = sesion.get("lectura") or {}
                tipo = L.get("tipo_torre") or "autosoportada"
                base, altura = L.get("torre_base"), L.get("torre_altura")
            else:
                tipo = _valor(sesion, "tipo_torre") or "autosoportada"
                base, altura = _valor(sesion, "torre_base"), _valor(sesion, "torre_altura")
        else:
            if not tiene_segunda_torre(sesion):
                return None
            tipo = _valor(sesion, "tipo_torre_2") or "autosoportada"
            base, altura = _valor(sesion, "torre_base_2"), _valor(sesion, "torre_altura_2")
        try:
            b, h = float(base), float(altura)
        except (TypeError, ValueError):
            return None
        if b <= 0 or h <= 0:
            return None
        return str(tipo), b, h

    torres = []
    for n in ("1", "2"):
        datos = _tipo_base_altura(n)
        if not datos:
            continue
        tipo, base, altura = datos
        equipos = [
            e for e in (sesion.get("torre_equipos") or [])
            if str(e.get("torre_id") or "1") == n
        ]
        torres.append({
            "id": n,
            "tipo": tipo,
            "base": base,
            "altura": altura,
            "equipos": equipos,
            "nombre": "TORRE 1" if n == "1" else "TORRE 2",
        })
    return torres


def asegurar_rf_punta(sesion: dict) -> bool:
    """Tres sectores RF por torre (una pata cada uno) a la altura de esa torre."""
    cambio = False
    equipos = sesion.setdefault("torre_equipos", [])
    for torre in listar_torres(sesion):
        n = torre["id"]
        altura = torre["altura"]
        flag = "rf_punta_listo" if n == "1" else "rf_punta_listo_2"
        propios = [e for e in equipos if str(e.get("torre_id") or "1") == n]
        if not sesion.get(flag):
            if not any(str(e.get("tipo") or "").lower() == "rf" for e in propios):
                for pata in ("A", "B", "C"):
                    equipos.append({
                        "id": f"t{n}-rf{pata}",
                        "tipo": "rf",
                        "pata": pata,
                        "torre_id": n,
                        "nombre": "RF",
                        "altura": round(altura, 3),
                        "en_punta": True,
                    })
            sesion[flag] = True
            cambio = True
        for equipo in equipos:
            if str(equipo.get("torre_id") or "1") != n:
                continue
            if equipo.get("en_punta") and abs(float(equipo.get("altura") or 0) - altura) > 0.01:
                equipo["altura"] = round(altura, 3)
                cambio = True
    return cambio


def preparar_ubicacion(sesion: dict) -> None:
    if pendientes(sesion):
        raise RuntimeError("Todavía hay preguntas sin responder.")
    if not sesion.get("piezas"):
        sesion["piezas"], sesion["puerta"] = construir_piezas(sesion)


def mover_ubicacion(sesion: dict, piezas: list, puerta: dict) -> None:
    preparar_ubicacion(sesion)
    ancho, fondo = _predio(sesion)
    llegadas = {p["id"]: p for p in piezas}
    for pieza in sesion["piezas"]:
        nueva = llegadas.get(pieza["id"])
        if not nueva:
            continue
        pieza["x"] = float(nueva["x"])
        pieza["y"] = float(nueva["y"])
        pieza["ang"] = round(float(nueva.get("ang") or 0) % 360, 2)
        if "verts" in nueva and nueva["verts"]:
            pieza["verts"] = [[float(a), float(b)] for a, b in nueva["verts"]]
            xs = [v[0] for v in pieza["verts"]]
            ys = [v[1] for v in pieza["verts"]]
            pieza["w"] = max(xs) - min(xs) if xs else pieza["w"]
            pieza["h"] = max(ys) - min(ys) if ys else pieza["h"]
        if "aristas" in nueva and nueva["aristas"]:
            pieza["aristas"] = [float(a) for a in nueva["aristas"]]
        if "anclajes" in nueva:
            pieza["anclajes"] = [[float(a), float(b)] for a, b in (nueva["anclajes"] or [])]
        _encajar(pieza, ancho, fondo)
    sesion["puerta"] = _puerta_valida(puerta, ancho, fondo)


def listar_sitios() -> list[dict]:
    SITIOS.mkdir(exist_ok=True)
    salida = []
    for carpeta in sorted(SITIOS.iterdir()):
        if not carpeta.is_dir():
            continue
        meta_p = carpeta / "meta.json"
        ses_p = carpeta / "sesion.json"
        if not ses_p.is_file():
            continue
        meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.is_file() else {}
        sesion = json.loads(ses_p.read_text(encoding="utf-8"))
        caj = sesion.get("cajetin") or {}
        salida.append({
            "clave": carpeta.name,
            "sitio": caj.get("sitio") or meta.get("clave") or carpeta.name,
            "archivo": sesion.get("archivo") or meta.get("archivo_origen") or "",
            "salidas": meta.get("salidas") or sesion.get("pdf") or {},
            "tiene_croquis": (carpeta / "croquis.png").is_file(),
        })
    return salida


def regenerar_sitio(carpeta: Path) -> dict:
    """Vuelve a generar PDF/DXF de un sitio archivado y actualiza su sesión/meta."""
    import tempfile

    ses_p = carpeta / "sesion.json"
    if not ses_p.is_file():
        raise FileNotFoundError(carpeta.name)
    sesion = json.loads(ses_p.read_text(encoding="utf-8"))
    # Exporta a carpeta temporal: en Windows no se puede copy2 de un archivo sobre sí mismo.
    with tempfile.TemporaryDirectory(prefix="planos-regen-") as tmp:
        salidas = exportar(sesion, Path(tmp))
    sesion["pdf"] = salidas
    ses_p.write_text(json.dumps(sesion, ensure_ascii=False, indent=2), encoding="utf-8")
    return salidas


def regenerar_todos_sitios() -> dict:
    """Regenera planta/elevación de todos los sitios en sitios/."""
    SITIOS.mkdir(exist_ok=True)
    ok: list[str] = []
    errores: list[dict] = []
    for carpeta in sorted(SITIOS.iterdir()):
        if not carpeta.is_dir() or not (carpeta / "sesion.json").is_file():
            continue
        try:
            regenerar_sitio(carpeta)
            ok.append(carpeta.name)
        except Exception as exc:  # noqa: BLE001 — un sitio no debe tumbar el lote
            errores.append({"clave": carpeta.name, "error": str(exc)})
    return {"ok": ok, "errores": errores}


def zip_pdfs_sitios() -> bytes:
    """ZIP con todos los PDF de sitios/<clave>/ (planta + elevaciones)."""
    import io
    import zipfile

    buf = io.BytesIO()
    claves_pdf = ("planta", "elevacion", "elevacion_t2")
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for item in listar_sitios():
            clave = item["clave"]
            sal = item.get("salidas") or {}
            for campo in claves_pdf:
                nombre = sal.get(campo)
                if not nombre:
                    continue
                ruta = SITIOS / clave / nombre
                if ruta.is_file():
                    zf.write(ruta, arcname=f"{clave}/{nombre}")
            # Por si meta está desfasada: incluye cualquier PDF del folder.
            if not any(sal.get(c) for c in claves_pdf):
                for pdf in sorted((SITIOS / clave).glob("*.pdf")):
                    zf.write(pdf, arcname=f"{clave}/{pdf.name}")
    return buf.getvalue()


def abrir_sitio(clave: str, sesiones_dir: Path) -> dict:
    """Restaura un sitio archivado como sesión editable."""
    origen = SITIOS / clave
    ses_p = origen / "sesion.json"
    if not ses_p.is_file():
        raise FileNotFoundError(clave)
    sesion = json.loads(ses_p.read_text(encoding="utf-8"))
    import uuid
    sesion["id"] = uuid.uuid4().hex[:12]
    carpeta = sesiones_dir / sesion["id"]
    carpeta.mkdir(parents=True)
    croquis = origen / "croquis.png"
    if croquis.is_file():
        shutil.copy2(croquis, carpeta / "croquis.png")
    for nombre in (sesion.get("pdf") or {}).values():
        if not nombre or not isinstance(nombre, str):
            continue
        src = origen / nombre
        if src.is_file():
            shutil.copy2(src, carpeta / nombre)
    (carpeta / "sesion.json").write_text(
        json.dumps(sesion, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return sesion


def exportar(sesion: dict, carpeta: Path) -> dict:
    if pendientes(sesion):
        raise RuntimeError("Todavía hay preguntas sin responder.")
    preparar_ubicacion(sesion)
    modelo = _modelo(sesion)
    modelo["piezas"] = sesion["piezas"]
    modelo["puerta"] = sesion["puerta"]
    planta = _planta(modelo)
    nota = ""
    caj = _filas(sesion, "PLANTA", "RF-01", "SIN ESC.")
    clave = _clave_archivo(sesion)
    ruta_p = carpeta / f"{clave}-PLANTA.pdf"
    ruta_dxf_p = carpeta / f"{clave}-PLANTA.dxf"
    titulo_p = "PLANO: DISTRIBUCION DE EQUIPOS EN PLANTA"
    guardar_pdf(planta, str(ruta_p), titulo_p, caj, nota)
    guardar_dxf(planta, str(ruta_dxf_p))
    salidas = {
        "planta": ruta_p.name,
        "planta_dxf": ruta_dxf_p.name,
        "elevacion": None,
        "elevacion_dxf": None,
        "elevacion_t2": None,
        "elevacion_t2_dxf": None,
    }
    torres = listar_torres(sesion)
    for i, torre in enumerate(torres):
        m_t = {
            "torre_base": torre["base"],
            "torre_altura": torre["altura"],
            "tipo_torre": torre["tipo"],
            "torre_equipos": torre["equipos"],
        }
        elev = _elevacion(m_t)
        sufijo = "" if i == 0 else "-T2"
        lamina = "RF-02" if i == 0 else "RF-03"
        titulo = "ELEVACION" if i == 0 else "ELEVACION TORRE 2"
        caj_e = _filas(sesion, titulo, lamina, "ESC:100/75")
        ruta_e = carpeta / f"{clave}-ELEVACION{sufijo}.pdf"
        ruta_dxf_e = carpeta / f"{clave}-ELEVACION{sufijo}.dxf"
        guardar_pdf(
            elev, str(ruta_e), f"PLANO: DISTRIBUCION DE EQUIPOS EN {titulo}", caj_e,
            f"{torre['nombre']}. Cotas en metros. El dibujo sigue la altura real de la torre.",
            exagerar_x=1 if elev.imagenes else 6,
        )
        guardar_dxf(elev, str(ruta_dxf_e))
        if i == 0:
            salidas["elevacion"] = ruta_e.name
            salidas["elevacion_dxf"] = ruta_dxf_e.name
        else:
            salidas["elevacion_t2"] = ruta_e.name
            salidas["elevacion_t2_dxf"] = ruta_dxf_e.name
    sitio = archivar_sitio(sesion, carpeta, salidas)
    salidas["sitio"] = sitio.name
    return salidas


def _resp(sesion: dict, duda_id: str) -> dict | None:
    for d in sesion["dudas"]:
        if d["id"] == duda_id and d.get("respuesta"):
            return d["respuesta"]
    return None


def _valor(sesion: dict, duda_id: str):
    r = _resp(sesion, duda_id)
    if not r:
        return None
    if r["accion"] in ("descartar", "no"):
        return None
    if r["accion"] == "confirmar":
        return next(d["valor"] for d in sesion["dudas"] if d["id"] == duda_id)
    if r["accion"] in ("valor", "si"):
        return r.get("valor")
    if r["accion"] == "texto":
        return r.get("nota") or r.get("valor")
    return r.get("valor")


def _modelo(sesion: dict) -> dict:
    if sesion["modo"] == "croquis":
        L = sesion["lectura"]
        sep = L["sep_paredilla"]
        if (_resp(sesion, "d107") or {}).get("accion") == "confirmar":
            sep = 1.07
        notas = []
        for origen in ("d200", "d700"):
            if (_resp(sesion, origen) or {}).get("accion") == "confirmar":
                que = _valor(sesion, origen + "_que") or "sin ubicar"
                cifra = next(d["valor"] for d in sesion["dudas"] if d["id"] == origen)
                notas.append(f"{cifra:.2f} m: {que}")
        torres = listar_torres(sesion)
        t1 = torres[0] if torres else None
        return {
            "ancho": L["predio"][0],
            "fondo": L["predio"][1],
            "desde_izquierda": _valor(sesion, "d190"),
            "desde_arriba": _valor(sesion, "d220"),
            "plinto": L["plinto"],
            "cwp": L["cwp"],
            "paredilla": L["paredilla"],
            "cuarto": L["cuarto"],
            "sep_paredilla": sep,
            "sep_torre": L["sep_torre"],
            "torre_base": t1["base"] if t1 else L["torre_base"],
            "torre_altura": t1["altura"] if t1 else L["torre_altura"],
            "tipo_torre": (t1["tipo"] if t1 else L.get("tipo_torre")) or "autosoportada",
            "equipos": [],
            "torre_equipos": list((t1 or {}).get("equipos") or []),
            "torres": torres,
            "notas": notas,
        }
    ancho = float(_valor(sesion, "ancho"))
    fondo = float(_valor(sesion, "fondo"))
    torres = listar_torres(sesion)
    t1 = torres[0] if torres else None
    return {
        "ancho": ancho,
        "fondo": fondo,
        "desde_izquierda": None,
        "desde_arriba": None,
        "plinto": None,
        "cwp": None,
        "paredilla": None,
        "cuarto": None,
        "sep_paredilla": None,
        "sep_torre": None,
        "torre_base": t1["base"] if t1 else float(_valor(sesion, "torre_base") or 0),
        "torre_altura": t1["altura"] if t1 else float(_valor(sesion, "torre_altura") or 0),
        "tipo_torre": (t1["tipo"] if t1 else str(_valor(sesion, "tipo_torre") or "autosoportada")),
        "equipos": list(sesion.get("equipos") or []),
        "torre_equipos": list((t1 or {}).get("equipos") or []),
        "torres": torres,
        "notas": [],
    }


def _filas(sesion: dict, hoja: str, rf: str, escala: str) -> list[tuple[str, str]]:
    c = sesion["cajetin"]
    if _valor(sesion, "sitio"):
        c["sitio"] = str(_valor(sesion, "sitio"))
    if _valor(sesion, "clave"):
        c["clave"] = str(_valor(sesion, "clave"))
    return [
        ("PROYECTO", c["proyecto"]),
        ("NOMBRE", c["nombre"]),
        ("DIRECCION", c["direccion"]),
        ("SITIO", c["sitio"] or "—"),
        ("CLAVE", c["clave"] or "—"),
        ("ACOTACION", c["acotacion"]),
        ("REVISO", c["reviso"]),
        ("APROBO", c["aprobo"]),
        ("DIBUJO", c["dibujo"]),
        ("FECHA", c["fecha"]),
        ("TITULO", f"DISTRIBUCION DE EQUIPOS EN {hoja}"),
        ("ESCALA", escala),
        ("LAMINA", rf),
    ]


def construir_piezas(sesion: dict) -> tuple[list, dict]:
    m = _modelo(sesion)
    ancho, alto = m["ancho"], m["fondo"]
    piezas: list[dict] = []
    if m["plinto"]:
        pw, ph = m["plinto"]
        px = m["desde_izquierda"] if m["desde_izquierda"] is not None else 0.4
        py = alto - m["desde_arriba"] - ph if m["desde_arriba"] is not None else alto - ph - 0.5
        cw, ch = m["cwp"]
        piezas.append({
            "id": "plinto", "nombre": "CWP", "forma": "rect",
            "x": px, "y": py, "w": pw, "h": ph, "ang": 0,
            "hijos": [
                {"dx": 0.27, "dy": 0.39, "w": cw, "h": ch, "nombre": "CWP"},
                {"dx": 1.37, "dy": 1.46, "w": cw, "h": ch, "nombre": "CWP"},
            ],
        })
        tipo = m.get("tipo_torre") or "autosoportada"
        if tipo == "autosoportada":
            verts = _triangulo((4.78, 3.78), (8.28, 2.74), (7.23, 6.64), m["torre_base"])
            piezas.append(_torre_pieza(verts, m["torre_base"], tipo=tipo, pieza_id="torre", torre_id="1"))
        else:
            piezas.append(_torre_por_tipo(tipo, m["torre_base"], (4.78, 3.78), pieza_id="torre", torre_id="1"))
            verts = [(4.78, 3.78), (4.78 + m["torre_base"], 3.78), (4.78 + m["torre_base"] / 2, 3.78 + m["torre_base"])]
        ca, cf = m["cuarto"]
        oeste = min(verts, key=lambda p: p[0])
        cx = max(0.15, oeste[0] - m["sep_torre"] - ca)
        cy = max(0.3, oeste[1] - cf / 2)
        piezas.append({"id": "electrico", "nombre": "ELECTRICO", "forma": "rect", "x": cx, "y": cy, "w": ca, "h": cf, "ang": 0, "hijos": []})
        pa, pl = m["paredilla"]
        piezas.append({
            "id": "paredilla", "nombre": "PAREDILLA", "forma": "rect",
            "x": 0.15, "y": cy + cf + m["sep_paredilla"], "w": pa, "h": pl, "ang": 0, "hijos": [],
        })
    else:
        y = 0.4
        for i, eq in enumerate(m["equipos"]):
            pieza = _equipo_pieza(str(eq.get("id") or f"eq{i}"), eq)
            if y + pieza["h"] > alto - 0.2:
                break
            pieza["x"], pieza["y"] = 0.4, y
            piezas.append(pieza)
            y += pieza["h"] + 0.35
        torres = m.get("torres") or []
        if not torres and m.get("torre_base"):
            torres = [{
                "id": "1", "tipo": m.get("tipo_torre") or "autosoportada",
                "base": m["torre_base"], "altura": m.get("torre_altura"),
            }]
        orígenes = [
            (max(0.5, ancho - (torres[0]["base"] if torres else 3) - 0.6), 0.6),
            (0.5, 0.6),
        ]
        for i, torre in enumerate(torres[:2]):
            lado = float(torre["base"])
            origen = orígenes[i] if i < len(orígenes) else (0.5 + i * (lado + 0.8), 0.6)
            pid = "torre" if torre["id"] == "1" else "torre2"
            nombre = "TORRE" if torre["id"] == "1" else "TORRE 2"
            piezas.append(_torre_por_tipo(
                torre.get("tipo") or "autosoportada", lado, origen,
                pieza_id=pid, torre_id=str(torre["id"]), nombre=nombre,
            ))
    for pieza in piezas:
        pieza["x"] = _clamp(pieza["x"], 0, max(0, ancho - pieza["w"]))
        pieza["y"] = _clamp(pieza["y"], 0, max(0, alto - pieza["h"]))
    return piezas, _puerta_valida({"lado": "oeste", "desde": 1.2, "ancho": 1.0}, ancho, alto)


def _equipo_pieza(id_: str, eq: dict) -> dict:
    nombre = str(eq.get("nombre") or "EQUIPO")[:40]
    if eq.get("poligono") and eq.get("aristas"):
        aristas = [float(a) for a in eq["aristas"]]
        verts = _poligono_desde_aristas(aristas)
        xs = [p[0] for p in verts]
        ys = [p[1] for p in verts]
        x0, y0 = min(xs), min(ys)
        local = [[p[0] - x0, p[1] - y0] for p in verts]
        return {
            "id": id_, "nombre": nombre, "forma": "poly",
            "x": 0, "y": 0, "w": max(xs) - x0, "h": max(ys) - y0, "ang": 0,
            "verts": local, "aristas": aristas, "hijos": [],
        }
    w, h = float(eq["ancho"]), float(eq["alto"])
    return {
        "id": id_, "nombre": nombre, "forma": "rect",
        "x": 0, "y": 0, "w": w, "h": h, "ang": 0, "hijos": [],
    }


def _poligono_desde_aristas(aristas: list[float]) -> list[tuple[float, float]]:
    import math
    if len(aristas) < 3:
        raise ValueError("Un polígono necesita al menos 3 aristas.")
    n = len(aristas)
    ang = 0.0
    x = y = 0.0
    verts = [(x, y)]
    giro = 2 * math.pi / n
    for largo in aristas[:-1]:
        x += largo * math.cos(ang)
        y += largo * math.sin(ang)
        verts.append((x, y))
        ang += giro
    return verts


def _torre_por_tipo(
    tipo: str, lado: float, origen: tuple[float, float],
    pieza_id: str = "torre", torre_id: str = "1", nombre: str | None = None,
) -> dict:
    if tipo == "monopolo":
        return _monopolo_pieza(origen, lado, pieza_id=pieza_id, torre_id=torre_id, nombre=nombre)
    verts = _triangulo(
        origen,
        (origen[0] + lado, origen[1]),
        (origen[0] + lado / 2, origen[1] + lado * (3 ** 0.5) / 2),
        lado,
    )
    pieza = _torre_pieza(verts, lado, tipo=tipo, pieza_id=pieza_id, torre_id=torre_id, nombre=nombre)
    if tipo == "arriostrada":
        pieza["anclajes"] = _anclajes_locales(pieza["verts"], 2.0)
    return pieza


def _monopolo_pieza(
    origen: tuple[float, float], diametro: float,
    pieza_id: str = "torre", torre_id: str = "1", nombre: str | None = None,
) -> dict:
    import math
    r = diametro / 2
    verts = []
    for i in range(12):
        a = 2 * math.pi * i / 12
        verts.append([r + r * math.cos(a), r + r * math.sin(a)])
    return {
        "id": pieza_id, "nombre": nombre or "MONOPOLO", "forma": "monopolo", "lado": diametro,
        "tipo_torre": "monopolo", "torre_id": torre_id,
        "x": origen[0], "y": origen[1], "w": diametro, "h": diametro, "ang": 0,
        "verts": verts, "hijos": [], "anclajes": [],
    }


def _anclajes_locales(verts: list, dist: float) -> list[list[float]]:
    import math
    cx = sum(v[0] for v in verts) / len(verts)
    cy = sum(v[1] for v in verts) / len(verts)
    out = []
    for x, y in verts:
        dx, dy = x - cx, y - cy
        largo = (dx * dx + dy * dy) ** 0.5 or 1
        out.append([x + dx / largo * dist, y + dy / largo * dist])
    # pasar a coords relativas al bbox de la pieza (verts ya son locales)
    return out


def _torre_pieza(
    verts, lado: float, tipo: str = "autosoportada",
    pieza_id: str = "torre", torre_id: str = "1", nombre: str | None = None,
) -> dict:
    xs = [p[0] for p in verts]
    ys = [p[1] for p in verts]
    x0, y0 = min(xs), min(ys)
    return {
        "id": pieza_id, "nombre": nombre or "TORRE", "forma": "torre", "lado": lado,
        "tipo_torre": tipo, "torre_id": torre_id,
        "x": x0, "y": y0, "w": max(xs) - x0, "h": max(ys) - y0, "ang": 0,
        "verts": [[p[0] - x0, p[1] - y0] for p in verts],
        "hijos": [], "anclajes": [],
    }


def _predio(sesion: dict) -> tuple[float, float]:
    m = _modelo(sesion)
    return float(m["ancho"]), float(m["fondo"])


def _clamp(valor: float, minimo: float, maximo: float) -> float:
    return round(min(max(valor, minimo), maximo), 3)


def _angulo(pieza: dict) -> float:
    return float(pieza.get("ang") or 0)


def _local_mundo(pieza: dict, lx: float, ly: float) -> tuple[float, float]:
    import math
    a = math.radians(_angulo(pieza))
    c, s = math.cos(a), math.sin(a)
    dx, dy = lx - pieza["w"] / 2, ly - pieza["h"] / 2
    cx, cy = pieza["x"] + pieza["w"] / 2, pieza["y"] + pieza["h"] / 2
    return (cx + dx * c - dy * s, cy + dx * s + dy * c)


def _contorno(pieza: dict) -> list[tuple[float, float]]:
    if pieza.get("forma") in ("torre", "poly", "monopolo", "arriostrada") and pieza.get("verts"):
        return [_local_mundo(pieza, x, y) for x, y in pieza["verts"]]
    w, h = pieza["w"], pieza["h"]
    return [_local_mundo(pieza, x, y) for x, y in ((0, 0), (w, 0), (w, h), (0, h))]


def _encajar(pieza: dict, ancho: float, fondo: float) -> None:
    pts = _contorno(pieza)
    minx, maxx = min(p[0] for p in pts), max(p[0] for p in pts)
    miny, maxy = min(p[1] for p in pts), max(p[1] for p in pts)
    dx = dy = 0.0
    if maxx - minx <= ancho + 1e-6:
        if minx < 0:
            dx = -minx
        elif maxx > ancho:
            dx = ancho - maxx
    else:
        dx = -minx
    if maxy - miny <= fondo + 1e-6:
        if miny < 0:
            dy = -miny
        elif maxy > fondo:
            dy = fondo - maxy
    else:
        dy = -miny
    pieza["x"] = round(pieza["x"] + dx, 3)
    pieza["y"] = round(pieza["y"] + dy, 3)


def _extremo(pts, dx: float, dy: float) -> tuple[float, float]:
    mejor = max(p[0] * dx + p[1] * dy for p in pts)
    sel = [p for p in pts if abs(p[0] * dx + p[1] * dy - mejor) < 1e-4]
    return (sum(p[0] for p in sel) / len(sel), sum(p[1] for p in sel) / len(sel))


def _rayo_segmento(ox, oy, dx, dy, ax, ay, bx, by):
    ex, ey = bx - ax, by - ay
    det = dx * ey - dy * ex
    if abs(det) < 1e-9:
        return None
    rx, ry = ax - ox, ay - oy
    t = (rx * ey - ry * ex) / det
    u = (rx * dy - ry * dx) / det
    if t > 1e-4 and -1e-6 <= u <= 1 + 1e-6:
        return t
    return None


def _dentro(x: float, y: float, poly) -> bool:
    dentro = False
    j = len(poly) - 1
    for i, (xi, yi) in enumerate(poly):
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-15) + xi):
            dentro = not dentro
        j = i
    return dentro


def _claros_de(pieza: dict, piezas: list, ancho: float, fondo: float) -> dict:
    propio = _contorno(pieza)
    otros = [(otra["nombre"], _contorno(otra)) for otra in piezas if otra["id"] != pieza["id"]]
    salida = {}
    for nombre, dx, dy in (
        ("izquierda", -1.0, 0.0), ("derecha", 1.0, 0.0),
        ("abajo", 0.0, -1.0), ("arriba", 0.0, 1.0),
    ):
        ox, oy = _extremo(propio, dx, dy)
        limite = ancho - ox if dx > 0 else ox if dx < 0 else fondo - oy if dy > 0 else oy
        mejor = limite if limite > 1e-4 else 0.0
        destino = "orilla"
        if any(_dentro(ox, oy, poly) for _, poly in otros):
            mejor, destino = 0.0, "encima"
        else:
            for etiqueta, poly in otros:
                n = len(poly)
                for i in range(n):
                    ax, ay = poly[i]
                    bx, by = poly[(i + 1) % n]
                    golpe = _rayo_segmento(ox, oy, dx, dy, ax, ay, bx, by)
                    if golpe is not None and golpe < mejor:
                        mejor, destino = golpe, etiqueta
        salida[nombre] = {
            "metros": round(mejor, 3),
            "desde": (ox, oy),
            "hasta": (ox + dx * mejor, oy + dy * mejor),
            "destino": destino,
        }
    return salida


def _puerta_valida(puerta: dict, ancho: float, fondo: float) -> dict:
    lado = puerta.get("lado") if puerta.get("lado") in ("oeste", "este", "sur", "norte") else "oeste"
    largo = fondo if lado in ("oeste", "este") else ancho
    abertura = _clamp(float(puerta.get("ancho") or 1), 0.4, largo)
    desde = _clamp(float(puerta.get("desde") or 0), 0, largo - abertura)
    return {"lado": lado, "desde": desde, "ancho": abertura}


def _planta(m: dict) -> Trazo:
    if m.get("piezas"):
        return _planta_piezas(m)
    t = Trazo()
    ancho, alto = m["ancho"], m["fondo"]
    t.rect(0, 0, ancho, alto, "azul", "PREDIO")
    t.cota_h(0, ancho, alto, alto + 1.15, f"{ancho:.2f}")
    t.cota_v(0, alto, ancho, ancho + 1.05, f"{alto:.2f}")
    if m["plinto"]:
        pw, ph = m["plinto"]
        px = m["desde_izquierda"] if m["desde_izquierda"] is not None else 0.4
        if m["desde_arriba"] is not None:
            py = alto - m["desde_arriba"] - ph
        else:
            py = alto - ph - 0.5
        t.rect(px, py, pw, ph, "azul", "EQUIPO")
        t.cota_h(px, px + pw, py + ph, py + ph + 0.4, f"{pw:.2f}")
        t.cota_v(py, py + ph, px + pw, px + pw + 0.45, f"{ph:.2f}")
        cw, ch = m["cwp"]
        _caja(t, px + 0.27, py + 0.39, cw, ch, "CWP")
        _caja(t, px + 1.37, py + 1.46, cw, ch, "CWP")
        t.cota_h(px + 0.27, px + 0.27 + cw, py + 0.39 + ch, py + 0.39 + ch + 0.25, f"{cw:.2f}")
        t.cota_v(py + 0.39, py + 0.39 + ch, px + 0.27, px + 0.27 - 0.32, f"{ch:.2f}")
        if m["desde_izquierda"] is not None:
            y = alto + 0.4
            t.linea(0, alto, 0, y, "rojo", "COTA")
            t.linea(px, alto, px, y, "rojo", "COTA")
            t.linea(0, y, px, y, "rojo", "COTA")
            t.texto(px / 2, y + 0.08, f"{m['desde_izquierda']:.2f}", 0.26, "rojo", "COTA", centro=True)
        verts = _triangulo((4.78, 3.78), (8.28, 2.74), (7.23, 6.64), m["torre_base"])
        _torre(t, verts)
        t.cota_alineada(verts[0], verts[1], -0.5, f"{m['torre_base']:.2f}")
        _anexos(t, m, verts)
    else:
        y = 0.4
        for eq in m["equipos"]:
            w, h = float(eq["ancho"]), float(eq["alto"])
            if y + h > alto - 0.3:
                break
            _caja(t, 0.4, y, w, h, eq["nombre"])
            y += h + 0.4
        if m["torre_base"]:
            lado = m["torre_base"]
            origen = (max(0.5, ancho - lado - 0.6), 0.6)
            verts = _triangulo(origen, (origen[0] + lado, origen[1]), (origen[0] + lado / 2, origen[1] + lado), lado)
            _torre(t, verts)
            t.cota_alineada(verts[0], verts[1], -0.45, f"{lado:.2f}")
    for i, nota in enumerate(m["notas"]):
        t.texto(0.2, -0.45 - i * 0.35, nota, 0.22, "gris", "TEXTO")
    _norte(t, -1.4, 4.0)
    return t


def _planta_piezas(m: dict) -> Trazo:
    t = Trazo()
    ancho, alto = m["ancho"], m["fondo"]
    puerta = m.get("puerta") or {"lado": "oeste", "desde": 1, "ancho": 1}
    _predio_con_puerta(t, ancho, alto, puerta)
    t.cota_h(0, ancho, alto, alto + 1.15, f"{ancho:.2f}")
    t.cota_v(0, alto, ancho, ancho + 1.05, f"{alto:.2f}")
    for pieza in m["piezas"]:
        _dibujar_pieza(t, pieza)
    ocupados_txt: list[tuple[float, float]] = []
    for pieza in m["piezas"]:
        _claros(t, pieza, m["piezas"], ancho, alto, ocupados_txt)
    for i, nota in enumerate(m["notas"]):
        t.texto(0.2, -0.45 - i * 0.35, nota, 0.22, "gris", "TEXTO")
    _norte(t, -1.4, 4.0)
    return t


def _dibujar_pieza(t: Trazo, pieza: dict) -> None:
    import math
    pts = _contorno(pieza)
    forma = pieza.get("forma")
    if forma in ("torre", "arriostrada") or (forma == "monopolo"):
        if forma == "monopolo":
            t.poly(pts, "rojo", "TORRE", cerrado=True)
            cx = pieza["x"] + pieza["w"] / 2
            cy = pieza["y"] + pieza["h"] / 2
            radio = pieza["w"] * 0.28
            anillo = [
                (cx + radio * math.cos(2 * math.pi * i / 16), cy + radio * math.sin(2 * math.pi * i / 16))
                for i in range(16)
            ]
            t.poly(anillo, "rojo", "TORRE")
        else:
            _torre(t, pts)
        t.cota_alineada(pts[0], pts[1], -0.45, f"{pieza.get('lado', pieza['w']):.2f}")
        for ax, ay in pieza.get("anclajes") or []:
            mx, my = _local_mundo(pieza, ax, ay)
            t.poly(
                [(mx - 0.12, my - 0.12), (mx + 0.12, my - 0.12), (mx + 0.12, my + 0.12), (mx - 0.12, my + 0.12)],
                "rojo", "TORRE",
            )
            # cable al vértice más cercano
            cercano = min(pts, key=lambda p: (p[0] - mx) ** 2 + (p[1] - my) ** 2)
            t.linea(cercano[0], cercano[1], mx, my, "rojo", "TORRE")
        return
    t.poly(pts, "azul", "EQUIPO")
    if not pieza.get("hijos"):
        _texto_dentro(t, pieza["nombre"], pts)
    aristas = pieza.get("aristas")
    if forma == "poly" and aristas and len(pts) >= 3:
        for i, largo in enumerate(aristas):
            a, b = pts[i], pts[(i + 1) % len(pts)]
            t.cota_alineada(a, b, -0.35, f"{float(largo):.2f}")
    elif len(pts) >= 3:
        t.cota_alineada(pts[0], pts[1], -0.4, f"{pieza['w']:.2f}")
        t.cota_alineada(pts[1], pts[2], -0.4, f"{pieza['h']:.2f}")
    for hijo in pieza.get("hijos") or []:
        dx, dy, hw, hh = hijo["dx"], hijo["dy"], hijo["w"], hijo["h"]
        caja = [
            _local_mundo(pieza, dx, dy),
            _local_mundo(pieza, dx + hw, dy),
            _local_mundo(pieza, dx + hw, dy + hh),
            _local_mundo(pieza, dx, dy + hh),
        ]
        t.poly(caja, "azul", "EQUIPO")
        _texto_dentro(t, hijo["nombre"], caja, 0.14)


def _alto_que_cabe(nombre: str, poly, alto_max: float) -> float:
    """Alto de letra, en metros, para que el rótulo horizontal quede dentro del polígono."""
    if not nombre or len(poly) < 3:
        return alto_max
    cx = sum(p[0] for p in poly) / len(poly)
    cy = sum(p[1] for p in poly) / len(poly)
    lo, hi, mejor = 0.035, alto_max, 0.035
    for _ in range(12):
        medio = (lo + hi) / 2
        ancho = len(nombre) * medio * 0.58
        alto = medio * 1.15
        esquinas = (
            (cx - ancho / 2, cy - alto / 2),
            (cx + ancho / 2, cy - alto / 2),
            (cx + ancho / 2, cy + alto / 2),
            (cx - ancho / 2, cy + alto / 2),
        )
        if all(_dentro(x, y, poly) for x, y in esquinas):
            mejor = medio
            lo = medio
        else:
            hi = medio
    return mejor


def _texto_dentro(t: Trazo, nombre: str, poly, alto_max: float = 0.2) -> None:
    if not nombre or len(poly) < 3:
        return
    cx = sum(p[0] for p in poly) / len(poly)
    cy = sum(p[1] for p in poly) / len(poly)
    t.texto(cx, cy, nombre, _alto_que_cabe(nombre, poly, alto_max), "azul", "EQUIPO", centro=True)


def _punteada(t: Trazo, x1, y1, x2, y2) -> None:
    dx, dy = x2 - x1, y2 - y1
    largo = (dx * dx + dy * dy) ** 0.5
    if largo < 0.04:
        return
    paso, hueco, recorrido = 0.16, 0.1, 0.0
    while recorrido < largo:
        fin = min(recorrido + paso, largo)
        t.linea(
            x1 + dx * recorrido / largo, y1 + dy * recorrido / largo,
            x1 + dx * fin / largo, y1 + dy * fin / largo,
            "gris", "COTA",
        )
        recorrido += paso + hueco


def _claros(
    t: Trazo, pieza: dict, piezas: list, ancho: float, alto: float,
    ocupados: list[tuple[float, float]] | None = None,
) -> None:
    if ocupados is None:
        ocupados = []
    for claro in _claros_de(pieza, piezas, ancho, alto).values():
        if claro["metros"] < 0.05 or claro["destino"] == "encima":
            continue
        x1, y1 = claro["desde"]
        x2, y2 = claro["hasta"]
        _punteada(t, x1, y1, x2, y2)
        dx, dy = x2 - x1, y2 - y1
        largo = (dx * dx + dy * dy) ** 0.5 or 1
        nx, ny = -dy / largo, dx / largo
        tx = (x1 + x2) / 2 + nx * 0.22
        ty = (y1 + y2) / 2 + ny * 0.22
        # Empuja un poco si otra cota ya está casi en el mismo sitio.
        for _ in range(8):
            if not any(abs(ox - tx) < 0.55 and abs(oy - ty) < 0.35 for ox, oy in ocupados):
                break
            tx += nx * 0.28
            ty += ny * 0.28
        ocupados.append((tx, ty))
        t.texto(tx, ty, f"{claro['metros']:.2f}", 0.2, "gris", "COTA", centro=True)


def _predio_con_puerta(t: Trazo, ancho: float, alto: float, puerta: dict) -> None:
    lado, desde, abertura = puerta["lado"], puerta["desde"], puerta["ancho"]
    def tramos(largo: float, recortar: bool) -> list[tuple[float, float]]:
        if not recortar:
            return [(0, largo)]
        salida = []
        if desde > 0.02:
            salida.append((0, desde))
        if desde + abertura < largo - 0.02:
            salida.append((desde + abertura, largo))
        return salida
    for a, b in tramos(alto, lado == "oeste"):
        t.linea(0, a, 0, b, "azul", "PREDIO")
    for a, b in tramos(alto, lado == "este"):
        t.linea(ancho, a, ancho, b, "azul", "PREDIO")
    for a, b in tramos(ancho, lado == "sur"):
        t.linea(a, 0, b, 0, "azul", "PREDIO")
    for a, b in tramos(ancho, lado == "norte"):
        t.linea(a, alto, b, alto, "azul", "PREDIO")
    _hoja_puerta(t, ancho, alto, puerta)


def _hoja_puerta(t: Trazo, ancho: float, alto: float, puerta: dict) -> None:
    import math
    lado, desde, abertura = puerta["lado"], puerta["desde"], puerta["ancho"]
    if lado in ("oeste", "este"):
        resto = alto - (desde + abertura)
        p_a, p_b = (0.0, desde) if lado == "oeste" else (ancho, desde), (
            (0.0, desde + abertura) if lado == "oeste" else (ancho, desde + abertura)
        )
    else:
        resto = ancho - (desde + abertura)
        p_a, p_b = (desde, 0.0) if lado == "sur" else (desde, alto), (
            (desde + abertura, 0.0) if lado == "sur" else (desde + abertura, alto)
        )

    if abertura > 1.5:
        _porton_doble(t, lado, p_a, p_b, abertura)
        etiqueta = f"PORTON {abertura:.2f}"
    else:
        _puerta_una_ala(t, lado, p_a, abertura)
        etiqueta = f"{abertura:.2f}"

    mx = (p_a[0] + p_b[0]) / 2
    my = (p_a[1] + p_b[1]) / 2
    t.texto(mx, my, etiqueta, 0.2, "rojo", "COTA", centro=True)
    t.texto(p_a[0], p_a[1], f"{desde:.2f}", 0.2, "gris", "COTA")
    t.texto(p_b[0], p_b[1], f"{resto:.2f}", 0.2, "gris", "COTA")


def _arco_cuarto(t: Trazo, cx, cy, r, ang0, ang1, color="rojo", capa="PREDIO", pasos=8):
    import math
    for i in range(pasos):
        a0 = ang0 + (ang1 - ang0) * i / pasos
        a1 = ang0 + (ang1 - ang0) * (i + 1) / pasos
        t.linea(
            cx + r * math.cos(a0), cy + r * math.sin(a0),
            cx + r * math.cos(a1), cy + r * math.sin(a1),
            color, capa,
        )


def _puerta_una_ala(t: Trazo, lado: str, origen, abertura: float) -> None:
    """Puerta de un ala abriendo hacia el interior del predio."""
    import math
    ox, oy = origen
    if lado == "oeste":
        t.linea(ox, oy, ox + abertura, oy, "rojo", "PREDIO")
        _arco_cuarto(t, ox, oy, abertura, 0, math.pi / 2)
    elif lado == "este":
        t.linea(ox, oy, ox - abertura, oy, "rojo", "PREDIO")
        _arco_cuarto(t, ox, oy, abertura, math.pi / 2, math.pi)
    elif lado == "sur":
        t.linea(ox, oy, ox, oy + abertura, "rojo", "PREDIO")
        _arco_cuarto(t, ox, oy, abertura, 0, math.pi / 2)
    else:
        t.linea(ox, oy, ox, oy - abertura, "rojo", "PREDIO")
        _arco_cuarto(t, ox, oy, abertura, -math.pi / 2, 0)


def _porton_doble(t: Trazo, lado: str, p_a, p_b, abertura: float) -> None:
    """Portón de dos hojas abriendo hacia afuera del predio."""
    import math
    mitad = abertura / 2
    ax, ay = p_a
    bx, by = p_b
    if lado == "oeste":
        # Bisagras en ambos extremos; hojas abiertas hacia -X (afuera).
        t.linea(ax, ay, ax - mitad, ay, "rojo", "PREDIO")
        t.linea(bx, by, bx - mitad, by, "rojo", "PREDIO")
        _arco_cuarto(t, ax, ay, mitad, math.pi / 2, math.pi)
        _arco_cuarto(t, bx, by, mitad, math.pi, 3 * math.pi / 2)
    elif lado == "este":
        t.linea(ax, ay, ax + mitad, ay, "rojo", "PREDIO")
        t.linea(bx, by, bx + mitad, by, "rojo", "PREDIO")
        _arco_cuarto(t, ax, ay, mitad, 0, math.pi / 2)
        _arco_cuarto(t, bx, by, mitad, -math.pi / 2, 0)
    elif lado == "sur":
        t.linea(ax, ay, ax, ay - mitad, "rojo", "PREDIO")
        t.linea(bx, by, bx, by - mitad, "rojo", "PREDIO")
        _arco_cuarto(t, ax, ay, mitad, math.pi, 3 * math.pi / 2)
        _arco_cuarto(t, bx, by, mitad, -math.pi / 2, 0)
    else:  # norte
        t.linea(ax, ay, ax, ay + mitad, "rojo", "PREDIO")
        t.linea(bx, by, bx, by + mitad, "rojo", "PREDIO")
        _arco_cuarto(t, ax, ay, mitad, math.pi / 2, math.pi)
        _arco_cuarto(t, bx, by, mitad, 0, math.pi / 2)


def _anexos(t: Trazo, m: dict, torre):
    pa, pl = m["paredilla"]
    ca, cf = m["cuarto"]
    oeste = min(torre, key=lambda p: p[0])
    cx = max(0.15, oeste[0] - m["sep_torre"] - ca)
    cy = max(0.3, oeste[1] - cf / 2)
    _caja(t, cx, cy, ca, cf, "ELECTRICO")
    t.cota_h(cx, cx + ca, cy + cf, cy + cf + 0.28, f"{ca:.2f}")
    t.cota_v(cy, cy + cf, cx + ca, cx + ca + 0.35, f"{cf:.2f}")
    px, py = 0.15, cy + cf + m["sep_paredilla"]
    _caja(t, px, py, pa, pl, "PAREDILLA")
    t.cota_v(py, py + pl, px + pa, px + pa + 0.35, f"{pl:.2f}")
    t.cota_h(px, px + pa, py, py - 0.3, f"{pa:.2f}")


def _caja(t: Trazo, x, y, w, h, nombre):
    t.rect(x, y, w, h, "azul", "EQUIPO")
    t.texto(x + w / 2, y + h / 2, nombre, 0.16, "azul", "EQUIPO", centro=True)


def _elevacion(m: dict) -> Trazo:
    from simbolos_elev import elevacion_con_fotos
    con_fotos = elevacion_con_fotos(m)
    if con_fotos is not None:
        return con_fotos
    t = Trazo()
    if not m["torre_altura"] or not m["torre_base"]:
        t.texto(0, 0, "Sin torre", 0.4, "negro", "TEXTO")
        return t
    h, base = m["torre_altura"], m["torre_base"]
    tipo = m.get("tipo_torre") or "autosoportada"
    accesorios = list(m.get("torre_equipos") or [])
    # Dos elevaciones 2D: cara A–B y cara B–C. Cada equipo va a la pata elegida.
    _torre_elev(t, 0, 0, base, h, "A", "B", tipo, accesorios)
    _torre_elev(t, base + 4.5, 0, base, h, "B", "C", tipo, accesorios)
    return t


def _torre_elev(t: Trazo, x, y, base, h, pata_izq, pata_der, tipo="autosoportada", accesorios=None):
    if tipo == "monopolo":
        _poste_elev(t, x, y, base, h)
    else:
        _celosia_elev(t, x, y, base, h)
    t.texto(x, y + h + 0.55, f"PATA {pata_izq}", 0.32, "negro", "TEXTO")
    t.texto(x + base, y + h + 0.55, f"PATA {pata_der}", 0.32, "negro", "TEXTO")
    t.cota_v(y, y + h, x + base + 0.35, x + base + 1.05, f"{h:.2f}")
    t.cota_h(x, x + base, y, y - 0.6, f"{base:.2f}")
    _dibujar_accesorios_elev(t, x, y, base, h, accesorios or [], pata_izq, pata_der)


def _celosia_elev(t: Trazo, x, y, base, h) -> None:
    """Torre de celosía: montantes, horizontales y cruces."""
    tramos = max(8, min(14, int(round(h / 3.2)) or 8))
    for i in range(tramos + 1):
        yy = y + h * i / tramos
        t.linea(x, yy, x + base, yy, "negro", "TORRE")
    for i in range(tramos):
        y0 = y + h * i / tramos
        y1 = y + h * (i + 1) / tramos
        t.linea(x, y0, x + base, y1, "rojo", "ENTRAMADO")
        t.linea(x + base, y0, x, y1, "rojo", "ENTRAMADO")
    t.linea(x, y, x, y + h, "negro", "TORRE")
    t.linea(x + base, y, x + base, y + h, "negro", "TORRE")
    # Plataforma de punta, donde suelen ir los sectores.
    t.linea(x - 0.22, y + h, x + base + 0.22, y + h, "negro", "TORRE")
    t.linea(x - 0.22, y + h + 0.12, x + base + 0.22, y + h + 0.12, "negro", "TORRE")
    t.linea(x - 0.22, y + h, x - 0.22, y + h + 0.12, "negro", "TORRE")
    t.linea(x + base + 0.22, y + h, x + base + 0.22, y + h + 0.12, "negro", "TORRE")


def _poste_elev(t: Trazo, x, y, base, h) -> None:
    """Monopolo: fuste con anillos y plataforma superior."""
    margen = base * 0.18
    t.rect(x + margen, y, base - 2 * margen, h, "negro", "TORRE")
    anillos = max(4, min(8, int(round(h / 8)) or 4))
    for i in range(1, anillos):
        yy = y + h * i / anillos
        t.linea(x + margen, yy, x + base - margen, yy, "rojo", "ENTRAMADO")
    t.linea(x, y + h, x + base, y + h, "negro", "TORRE")
    t.linea(x, y + h + 0.12, x + base, y + h + 0.12, "negro", "TORRE")
    t.linea(x, y + h, x, y + h + 0.12, "negro", "TORRE")
    t.linea(x + base, y + h, x + base, y + h + 0.12, "negro", "TORRE")


def _dibujar_accesorios_elev(
    t: Trazo, x, y, base, h, accesorios: list, pata_izq: str, pata_der: str,
) -> None:
    """Coloca cada equipo solo en la pata de esta cara (izq/der)."""
    izq = pata_izq.upper()
    der = pata_der.upper()
    ordenados = sorted(accesorios, key=lambda a: float(a.get("altura") or 0), reverse=True)
    en_cara = []
    for acc in ordenados:
        pata = str(acc.get("pata") or "A").upper().replace("PATA", "").strip()
        if pata not in (izq, der):
            continue
        en_cara.append((acc, pata == der))
    # Evita solape de leyendas cuando hay varias a la misma altura o muy cerca.
    puestos: list[tuple[float, float, float]] = []  # x_txt, y_txt, alto_bloque

    def _y_libre(x_txt: float, y_nom: float, bloque: float) -> float:
        yy = y_nom
        paso = bloque * 1.25
        for _ in range(16):
            if not any(
                abs(px - x_txt) < 3.2 and abs(py - yy) < (bloque + pb) * 0.55
                for px, py, pb in puestos
            ):
                break
            yy -= paso
        puestos.append((x_txt, yy, bloque))
        return yy

    for acc, derecha in en_cara:
        tipo = (acc.get("tipo") or "rf").lower()
        alt = float(acc.get("altura") or 0)
        if alt <= 0 or alt > h + 0.05:
            continue
        yy = y + alt
        if derecha:
            ancla_x = x + base
            fuera = 1.0
        else:
            ancla_x = x
            fuera = -1.0
        etiqueta = str(acc.get("nombre") or _etiqueta_accesorio(tipo))
        _figura_accesorio(t, ancla_x, yy, fuera, tipo)
        alto_txt = 0.28
        linea_h = f"h={alt:.2f}"
        ancho = max(len(etiqueta), len(linea_h)) * alto_txt * 0.55
        if derecha:
            x_txt = ancla_x + 2.8
        else:
            x_txt = ancla_x - 2.8 - ancho
        y_nom = _y_libre(x_txt, yy + 0.2, alto_txt * 2.0)
        t.texto(x_txt, y_nom, etiqueta, alto_txt, "azul", "TEXTO")
        t.texto(x_txt, y_nom - 0.48, linea_h, alto_txt, "azul", "TEXTO")


def _etiqueta_accesorio(tipo: str) -> str:
    if tipo == "mw":
        return "MW"
    if tipo == "rf":
        return "RF"
    return "SOP. VACIO"


def _figura_accesorio(t: Trazo, ancla_x: float, yy: float, fuera: float, tipo: str) -> None:
    """La cota marca la altura. El RF llega hasta esa altura; el plato y el soporte se centran ahí."""
    import math
    if tipo == "rf":
        w, hh = 0.85, 4.2
        x0 = ancla_x + fuera * 0.18 if fuera > 0 else ancla_x + fuera * 0.18 - w
        t.rect(x0, yy - hh, w, hh, "azul", "EQUIPO")
        t.linea(x0 + 0.16, yy - 0.55, x0 + w - 0.16, yy - 0.55, "azul", "EQUIPO")
        t.linea(x0 + 0.16, yy - hh + 0.55, x0 + w - 0.16, yy - hh + 0.55, "azul", "EQUIPO")
        t.linea(x0 + w / 2, yy - 0.55, x0 + w / 2, yy - hh + 0.55, "azul", "EQUIPO")
        soporte = x0 if fuera < 0 else x0 + w
        t.linea(ancla_x, yy - 0.7, soporte, yy - 0.7, "azul", "EQUIPO")
        t.linea(ancla_x, yy - 1.8, soporte, yy - 1.4, "azul", "EQUIPO")
    elif tipo == "mw":
        radio, fondo = 1.7, 0.7
        boca_x = ancla_x + fuera * 2.4
        pasos = 12
        lomo = []
        for i in range(pasos + 1):
            avance = i / pasos
            py = yy + radio * (1 - 2 * avance)
            panza = 1 - (2 * avance - 1) ** 2
            lomo.append((boca_x - fuera * fondo * panza, py))
        t.poly(lomo, "azul", "EQUIPO", cerrado=False)
        t.linea(lomo[0][0], lomo[0][1], lomo[-1][0], lomo[-1][1], "azul", "EQUIPO")
        t.linea(ancla_x, yy, lomo[pasos // 2][0], yy, "azul", "EQUIPO")
    else:
        reach = 2.3
        extremo = ancla_x + fuera * reach
        t.linea(ancla_x, yy, extremo, yy, "azul", "EQUIPO")
        t.linea(ancla_x, yy - 1.1, extremo, yy, "azul", "EQUIPO")
        placa = 0.08 if fuera > 0 else -0.08
        t.rect(extremo if fuera > 0 else extremo - 0.08, yy - 0.28, abs(placa), 0.56, "azul", "EQUIPO")


def _torre(t: Trazo, verts):
    """Planta de torre triangular: caras, anillo interior y placas de pata."""
    t.poly(verts, "azul", "TORRE")
    cx = sum(p[0] for p in verts) / 3
    cy = sum(p[1] for p in verts) / 3
    interior = [(cx + (p[0] - cx) * 0.42, cy + (p[1] - cy) * 0.42) for p in verts]
    t.poly(interior, "azul", "TORRE")
    for i, p in enumerate(verts):
        q = verts[(i + 1) % len(verts)]
        medio = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
        t.linea(interior[i][0], interior[i][1], medio[0], medio[1], "azul", "TORRE")
        t.linea(interior[(i + 1) % len(verts)][0], interior[(i + 1) % len(verts)][1], medio[0], medio[1], "azul", "TORRE")
        t.linea(cx, cy, p[0], p[1], "azul", "TORRE")
        t.rect(p[0] - 0.22, p[1] - 0.22, 0.44, 0.44, "azul", "TORRE")


def _norte(t: Trazo, x, y):
    t.poly([(x, y + 0.8), (x - 0.26, y), (x + 0.26, y)], "amarillo", "NORTE")
    t.texto(x + 0.08, y + 0.9, "N", 0.26, "rojo", "NORTE")


def _triangulo(a, b, ref, lado: float):
    import math
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    largo = (dx * dx + dy * dy) ** 0.5 or 1
    ux, uy = dx / largo * lado, dy / largo * lado
    ang = math.radians(60)
    candidatos = []
    for signo in (1, -1):
        ca, sa = math.cos(signo * ang), math.sin(signo * ang)
        candidatos.append((ax + ux * ca - uy * sa, ay + ux * sa + uy * ca))
    punta = min(candidatos, key=lambda p: (p[0] - ref[0]) ** 2 + (p[1] - ref[1]) ** 2)
    return (a, (ax + ux, ay + uy), punta)

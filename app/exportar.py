"""Pasa una sesión ya respondida a los PDF de planta y elevación."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(r"C:\Planos\generador")))

from dibujar import Trazo, guardar_pdf
from lectura import pendientes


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
        _encajar(pieza, ancho, fondo)
    sesion["puerta"] = _puerta_valida(puerta, ancho, fondo)


def exportar(sesion: dict, carpeta: Path) -> dict:
    if pendientes(sesion):
        raise RuntimeError("Todavía hay preguntas sin responder.")
    preparar_ubicacion(sesion)
    modelo = _modelo(sesion)
    modelo["piezas"] = sesion["piezas"]
    modelo["puerta"] = sesion["puerta"]
    planta = _planta(modelo)
    elev = _elevacion(modelo)
    nota = "Medidas confirmadas antes de exportar."
    caj = _filas(sesion, "PLANTA", "RF-01", "SIN ESC.")
    caj_e = _filas(sesion, "ELEVACION", "RF-02", "ESC:100/75")
    clave = (sesion["cajetin"].get("clave") or "PLANO").replace(" ", "-")
    ruta_p = carpeta / f"{clave}-PLANTA.pdf"
    ruta_e = carpeta / f"{clave}-ELEVACION.pdf"
    titulo_p = "PLANO: DISTRIBUCION DE EQUIPOS EN PLANTA"
    titulo_e = "PLANO: DISTRIBUCION DE EQUIPOS EN ELEVACION"
    guardar_pdf(planta, str(ruta_p), titulo_p, caj, nota)
    if modelo["torre_altura"]:
        guardar_pdf(
            elev, str(ruta_e), titulo_e, caj_e,
            "La punta de la torre no se acota. El ancho dibujado es la base.",
            exagerar_x=6,
        )
    else:
        ruta_e = None
    return {"planta": ruta_p.name, "elevacion": ruta_e.name if ruta_e else None}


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
            "torre_base": L["torre_base"],
            "torre_altura": L["torre_altura"],
            "equipos": [],
            "notas": notas,
        }
    ancho = float(_valor(sesion, "ancho"))
    fondo = float(_valor(sesion, "fondo"))
    torre = (_resp(sesion, "hay_torre") or {}).get("accion") == "si"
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
        "torre_base": float(_valor(sesion, "torre_base")) if torre else None,
        "torre_altura": float(_valor(sesion, "torre_altura")) if torre else None,
        "equipos": list(sesion.get("equipos") or []),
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
        verts = _triangulo((4.78, 3.78), (8.28, 2.74), (7.23, 6.64), m["torre_base"])
        piezas.append(_torre_pieza(verts, m["torre_base"]))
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
            w, h = float(eq["ancho"]), float(eq["alto"])
            if y + h > alto - 0.2:
                break
            piezas.append({
                "id": f"eq{i}", "nombre": str(eq["nombre"])[:40], "forma": "rect",
                "x": 0.4, "y": y, "w": w, "h": h, "ang": 0, "hijos": [],
            })
            y += h + 0.35
        if m["torre_base"]:
            lado = m["torre_base"]
            origen = (max(0.5, ancho - lado - 0.6), 0.6)
            verts = _triangulo(origen, (origen[0] + lado, origen[1]), (origen[0] + lado / 2, origen[1] + lado), lado)
            piezas.append(_torre_pieza(verts, lado))
    for pieza in piezas:
        pieza["x"] = _clamp(pieza["x"], 0, max(0, ancho - pieza["w"]))
        pieza["y"] = _clamp(pieza["y"], 0, max(0, alto - pieza["h"]))
    return piezas, _puerta_valida({"lado": "oeste", "desde": 1.2, "ancho": 1.0}, ancho, alto)


def _torre_pieza(verts, lado: float) -> dict:
    xs = [p[0] for p in verts]
    ys = [p[1] for p in verts]
    x0, y0 = min(xs), min(ys)
    return {
        "id": "torre", "nombre": "TORRE", "forma": "torre", "lado": lado,
        "x": x0, "y": y0, "w": max(xs) - x0, "h": max(ys) - y0, "ang": 0,
        "verts": [[p[0] - x0, p[1] - y0] for p in verts],
        "hijos": [],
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
    if pieza.get("forma") == "torre":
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
    for pieza in m["piezas"]:
        _claros(t, pieza, m["piezas"], ancho, alto)
    for i, nota in enumerate(m["notas"]):
        t.texto(0.2, -0.45 - i * 0.35, nota, 0.22, "gris", "TEXTO")
    _norte(t, -1.4, 4.0)
    return t


def _dibujar_pieza(t: Trazo, pieza: dict) -> None:
    pts = _contorno(pieza)
    if pieza["forma"] == "torre":
        _torre(t, pts)
        t.cota_alineada(pts[0], pts[1], -0.45, f"{pieza.get('lado', pieza['w']):.2f}")
        return
    t.poly(pts, "azul", "EQUIPO")
    cx = pieza["x"] + pieza["w"] / 2
    cy = pieza["y"] + pieza["h"] / 2
    if not pieza.get("hijos"):
        t.texto(cx, cy, pieza["nombre"], 0.16, "azul", "EQUIPO", centro=True)
    if len(pts) >= 3:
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
        mx = sum(p[0] for p in caja) / 4
        my = sum(p[1] for p in caja) / 4
        t.texto(mx, my, hijo["nombre"], 0.14, "azul", "EQUIPO", centro=True)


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


def _claros(t: Trazo, pieza: dict, piezas: list, ancho: float, alto: float) -> None:
    for claro in _claros_de(pieza, piezas, ancho, alto).values():
        if claro["metros"] < 0.05 or claro["destino"] == "encima":
            continue
        x1, y1 = claro["desde"]
        x2, y2 = claro["hasta"]
        _punteada(t, x1, y1, x2, y2)
        dx, dy = x2 - x1, y2 - y1
        largo = (dx * dx + dy * dy) ** 0.5 or 1
        t.texto(
            (x1 + x2) / 2 - dy / largo * 0.16,
            (y1 + y2) / 2 + dx / largo * 0.16,
            f"{claro['metros']:.2f}",
            0.2, "gris", "COTA", centro=True,
        )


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
    if lado == "oeste":
        origen, hoja, hacia = (0, desde), (abertura, desde), (0, desde + abertura)
        resto = alto - (desde + abertura)
    elif lado == "este":
        origen, hoja, hacia = (ancho, desde), (ancho - abertura, desde), (ancho, desde + abertura)
        resto = alto - (desde + abertura)
    elif lado == "sur":
        origen, hoja, hacia = (desde, 0), (desde, abertura), (desde + abertura, 0)
        resto = ancho - (desde + abertura)
    else:
        origen, hoja, hacia = (desde, alto), (desde, alto - abertura), (desde + abertura, alto)
        resto = ancho - (desde + abertura)
    t.linea(origen[0], origen[1], hoja[0], hoja[1], "rojo", "PREDIO")
    pasos = 8
    for i in range(pasos):
        a0 = math.pi / 2 * i / pasos
        a1 = math.pi / 2 * (i + 1) / pasos
        # Cuarto de circunferencia del marco de la puerta hacia el predio.
        if lado == "oeste":
            p0 = (origen[0] + abertura * math.sin(a0), origen[1] + abertura * (1 - math.cos(a0)))
            p1 = (origen[0] + abertura * math.sin(a1), origen[1] + abertura * (1 - math.cos(a1)))
        elif lado == "este":
            p0 = (origen[0] - abertura * math.sin(a0), origen[1] + abertura * (1 - math.cos(a0)))
            p1 = (origen[0] - abertura * math.sin(a1), origen[1] + abertura * (1 - math.cos(a1)))
        elif lado == "sur":
            p0 = (origen[0] + abertura * (1 - math.cos(a0)), origen[1] + abertura * math.sin(a0))
            p1 = (origen[0] + abertura * (1 - math.cos(a1)), origen[1] + abertura * math.sin(a1))
        else:
            p0 = (origen[0] + abertura * (1 - math.cos(a0)), origen[1] - abertura * math.sin(a0))
            p1 = (origen[0] + abertura * (1 - math.cos(a1)), origen[1] - abertura * math.sin(a1))
        t.linea(p0[0], p0[1], p1[0], p1[1], "rojo", "PREDIO")
    t.texto((origen[0] + hacia[0]) / 2, (origen[1] + hacia[1]) / 2, f"{abertura:.2f}", 0.22, "rojo", "COTA", centro=True)
    t.texto(origen[0], origen[1], f"{desde:.2f}", 0.2, "gris", "COTA")
    t.texto(hacia[0], hacia[1], f"{resto:.2f}", 0.2, "gris", "COTA")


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
    t = Trazo()
    if not m["torre_altura"] or not m["torre_base"]:
        t.texto(0, 0, "Sin torre", 0.4, "negro", "TEXTO")
        return t
    h, base = m["torre_altura"], m["torre_base"]
    _torre_elev(t, 0, 0, base, h, "PATA B", "PATA A")
    _torre_elev(t, base + 3.2, 0, base, h, "PATA A", "PATA C")
    return t


def _torre_elev(t: Trazo, x, y, base, h, izq, der, paneles=18):
    for i in range(paneles):
        y0, y1 = y + h * i / paneles, y + h * (i + 1) / paneles
        t.linea(x, y0, x + base, y1, "rojo", "ENTRAMADO")
        t.linea(x + base, y0, x, y1, "rojo", "ENTRAMADO")
    t.rect(x, y, base, h, "negro", "TORRE")
    t.texto(x, y + h + 0.35, izq, 0.32, "negro", "TEXTO")
    t.texto(x + base, y + h + 0.35, der, 0.32, "negro", "TEXTO")
    t.cota_v(y, y + h, x + base + 0.25, x + base + 0.9, f"{h:.2f}")
    t.cota_h(x, x + base, y, y - 0.6, f"{base:.2f}")


def _torre(t: Trazo, verts):
    t.poly(verts, "azul", "TORRE")
    cx = sum(p[0] for p in verts) / 3
    cy = sum(p[1] for p in verts) / 3
    interior = [(cx + (p[0] - cx) * 0.45, cy + (p[1] - cy) * 0.45) for p in verts]
    t.poly(interior, "azul", "TORRE")
    for p in verts:
        t.linea(cx, cy, p[0], p[1], "azul", "TORRE")
        t.rect(p[0] - 0.18, p[1] - 0.18, 0.36, 0.36, "azul", "TORRE")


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

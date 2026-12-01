"""Aplicación: croquis, preguntas y PDF.

Se abre en esta computadora y en los equipos de la misma red WiFi.
"""

from __future__ import annotations

import json
import mimetypes
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import pymupdf
from PIL import Image

from exportar import (
    SITIOS,
    abrir_sitio,
    altura_torre,
    asegurar_rf_punta,
    exportar,
    listar_sitios,
    mover_ubicacion,
    preparar_ubicacion,
    regenerar_todos_sitios,
    zip_pdfs_sitios,
)
from lectura import (
    agregar_segunda_torre,
    nueva_sesion,
    pendientes,
    quitar_segunda_torre,
    responder,
    responder_lote,
    tiene_segunda_torre,
)

RAIZ = Path(__file__).resolve().parent
SESIONES = RAIZ / "sesiones"
VENDOR = RAIZ / "vendor"
HOST, PUERTO = "0.0.0.0", 8766
TIPOS_WEB = {
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".woff2": "font/woff2",
}
TIPOS_ARCHIVO = {
    ".pdf": "application/pdf",
    ".dxf": "application/dxf",
    ".png": "image/png",
    ".json": "application/json; charset=utf-8",
}


def _ids_equipos(sesion: dict) -> bool:
    """Cada equipo de predio lleva un id estable, para poder quitarlo después."""
    equipos = sesion.setdefault("equipos", [])
    usados = {e.get("id") for e in equipos if e.get("id")}
    cambio = False
    for i, equipo in enumerate(equipos):
        if equipo.get("id"):
            continue
        n = i
        while f"eq{n}" in usados:
            n += 1
        equipo["id"] = f"eq{n}"
        usados.add(equipo["id"])
        cambio = True
    return cambio


def _cargar(sesion_id: str) -> tuple[Path, dict]:
    carpeta = SESIONES / sesion_id
    meta = carpeta / "sesion.json"
    if not meta.is_file():
        raise FileNotFoundError(sesion_id)
    sesion = json.loads(meta.read_text(encoding="utf-8"))
    if _ids_equipos(sesion):
        _guardar(carpeta, sesion)
    return carpeta, sesion


def _guardar(carpeta: Path, sesion: dict) -> None:
    asegurar_rf_punta(sesion)
    (carpeta / "sesion.json").write_text(json.dumps(sesion, ensure_ascii=False, indent=2), encoding="utf-8")


def _publico(sesion: dict) -> dict:
    return {
        "id": sesion["id"],
        "archivo": sesion["archivo"],
        "modo": sesion["modo"],
        "cajetin": sesion["cajetin"],
        "lectura": sesion["lectura"],
        "equipos": sesion["equipos"],
        "torre_equipos": sesion.get("torre_equipos") or [],
        "dudas": sesion["dudas"],
        "piezas": sesion.get("piezas") or [],
        "puerta": sesion.get("puerta"),
        "pendientes": len(pendientes(sesion)),
        "pdf": sesion.get("pdf"),
        "num_torres": 2 if tiene_segunda_torre(sesion) else 1,
    }


class App(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        print("[planos]", fmt % args)

    def _json(self, codigo: int, data: dict) -> None:
        cuerpo = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def _bytes(self, codigo: int, data: bytes, tipo: str, descarga: str | None = None) -> None:
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(data)))
        if descarga:
            self.send_header("Content-Disposition", f'attachment; filename="{descarga}"')
        self.end_headers()
        self.wfile.write(data)

    def _vendor(self, partes: list[str]) -> None:
        base = VENDOR.resolve()
        archivo = base.joinpath(*partes[1:]).resolve()
        tipo = TIPOS_WEB.get(archivo.suffix.lower())
        if (base != archivo and base not in archivo.parents) or not tipo or not archivo.is_file():
            self._json(404, {"error": "No está ese recurso."})
            return
        self._bytes(200, archivo.read_bytes(), tipo)

    def do_GET(self) -> None:
        ruta = urlparse(self.path).path
        if ruta in ("/", "/index.html"):
            self._bytes(200, (RAIZ / "index.html").read_text(encoding="utf-8").encode("utf-8"), "text/html; charset=utf-8")
            return
        partes = [p for p in ruta.split("/") if p]
        if partes and partes[0] == "vendor":
            self._vendor(partes)
            return
        if partes == ["api", "sitios"]:
            self._json(200, {"sitios": listar_sitios()})
            return
        if partes == ["api", "sitios", "pdfs.zip"]:
            data = zip_pdfs_sitios()
            if not data or len(data) < 64:
                self._json(404, {"error": "No hay PDF para empaquetar."})
                return
            self._bytes(200, data, "application/zip", descarga="planos-todos-pdf.zip")
            return
        if len(partes) == 4 and partes[0] == "api" and partes[1] == "sitios" and partes[3] == "archivo":
            carpeta = (SITIOS / partes[2]).resolve()
            # nombre viene en query? better: /api/sitios/<clave>/archivo/<nombre>
            self._json(404, {"error": "Usa /api/sitios/<clave>/file/<nombre>."})
            return
        if len(partes) == 5 and partes[0] == "api" and partes[1] == "sitios" and partes[3] == "file":
            carpeta = (SITIOS / partes[2]).resolve()
            archivo = (carpeta / partes[4]).resolve()
            tipo = TIPOS_ARCHIVO.get(archivo.suffix.lower())
            if not str(carpeta).startswith(str(SITIOS.resolve())) or carpeta not in archivo.parents or not tipo or not archivo.is_file():
                self._json(404, {"error": "No está el archivo del sitio."})
                return
            self._bytes(200, archivo.read_bytes(), tipo)
            return
        if len(partes) == 3 and partes[0] == "api" and partes[1] == "sesion":
            try:
                _, sesion = _cargar(partes[2])
            except FileNotFoundError:
                self._json(404, {"error": "No está esa sesión."})
                return
            self._json(200, _publico(sesion))
            return
        if len(partes) == 3 and partes[0] == "api" and partes[1] == "imagen":
            carpeta = SESIONES / partes[2]
            imagen = carpeta / "croquis.png"
            if not imagen.is_file():
                self._json(404, {"error": "No está la imagen."})
                return
            self._bytes(200, imagen.read_bytes(), "image/png")
            return
        if len(partes) == 4 and partes[0] == "api" and partes[1] in ("pdf", "archivo"):
            carpeta = (SESIONES / partes[2]).resolve()
            archivo = (carpeta / partes[3]).resolve()
            tipo = TIPOS_ARCHIVO.get(archivo.suffix.lower())
            if carpeta not in archivo.parents or not tipo or not archivo.is_file():
                self._json(404, {"error": "No está el archivo."})
                return
            self._bytes(200, archivo.read_bytes(), tipo)
            return
        self._json(404, {"error": "No existe."})

    def do_POST(self) -> None:
        ruta = urlparse(self.path).path
        largo = int(self.headers.get("Content-Length", "0"))
        cuerpo = self.rfile.read(largo)
        partes = [p for p in ruta.split("/") if p]
        try:
            if partes == ["api", "subir"]:
                self._subir(cuerpo)
                return
            if partes == ["api", "sitios", "regenerar"]:
                self._json(200, regenerar_todos_sitios())
                return
            if len(partes) == 3 and partes[0] == "api" and partes[1] == "sitios":
                self._abrir_sitio(partes[2])
                return
            if len(partes) == 4 and partes[0] == "api" and partes[1] == "sesion" and partes[3] == "respuesta":
                self._respuesta(partes[2], cuerpo)
                return
            if len(partes) == 4 and partes[0] == "api" and partes[1] == "sesion" and partes[3] == "respuestas":
                self._respuestas(partes[2], cuerpo)
                return
            if len(partes) == 4 and partes[0] == "api" and partes[1] == "sesion" and partes[3] == "croquis":
                self._cambiar_croquis(partes[2], cuerpo)
                return
            if len(partes) == 4 and partes[0] == "api" and partes[1] == "sesion" and partes[3] == "equipo":
                self._equipo(partes[2], cuerpo)
                return
            if len(partes) == 5 and partes[0] == "api" and partes[1] == "sesion" and partes[3] == "equipo":
                self._equipo_item(partes[2], partes[4])
                return
            if len(partes) == 4 and partes[0] == "api" and partes[1] == "sesion" and partes[3] == "torre_equipo":
                self._torre_equipo(partes[2], cuerpo)
                return
            if len(partes) == 5 and partes[0] == "api" and partes[1] == "sesion" and partes[3] == "torre_equipo":
                self._torre_equipo_item(partes[2], partes[4], cuerpo)
                return
            if len(partes) == 4 and partes[0] == "api" and partes[1] == "sesion" and partes[3] == "torre2":
                self._torre2(partes[2], cuerpo)
                return
            if len(partes) == 4 and partes[0] == "api" and partes[1] == "sesion" and partes[3] == "preparar":
                self._preparar(partes[2])
                return
            if len(partes) == 4 and partes[0] == "api" and partes[1] == "sesion" and partes[3] == "ubicar":
                self._ubicar(partes[2], cuerpo)
                return
            if len(partes) == 4 and partes[0] == "api" and partes[1] == "sesion" and partes[3] == "exportar":
                self._exportar(partes[2])
                return
        except (KeyError, ValueError, RuntimeError, FileNotFoundError) as exc:
            self._json(400, {"error": str(exc)})
            return
        self._json(404, {"error": "No existe."})

    def _subir(self, cuerpo: bytes) -> None:
        data = json.loads(cuerpo.decode("utf-8"))
        nombre = Path(data.get("nombre") or "croquis").name
        raw = _b64(data.get("datos") or "")
        if not raw:
            raise ValueError("El archivo llegó vacío.")
        if len(raw) > 20_000_000:
            raise ValueError("El archivo pasa de 20 MB.")
        png, ancho_px, alto_px = _a_png(nombre, raw)
        sesion = nueva_sesion(nombre, ancho_px, alto_px)
        carpeta = SESIONES / sesion["id"]
        carpeta.mkdir(parents=True)
        (carpeta / "croquis.png").write_bytes(png)
        _guardar(carpeta, sesion)
        self._json(200, _publico(sesion))

    def _cambiar_croquis(self, sesion_id: str, cuerpo: bytes) -> None:
        carpeta, sesion = _cargar(sesion_id)
        data = json.loads(cuerpo.decode("utf-8"))
        nombre = Path(data.get("nombre") or "croquis").name
        raw = _b64(data.get("datos") or "")
        if not raw:
            raise ValueError("El archivo llegó vacío.")
        if len(raw) > 20_000_000:
            raise ValueError("El archivo pasa de 20 MB.")
        png, _, _ = _a_png(nombre, raw)
        (carpeta / "croquis.png").write_bytes(png)
        sesion["archivo"] = nombre
        _guardar(carpeta, sesion)
        self._json(200, _publico(sesion))

    def _abrir_sitio(self, clave: str) -> None:
        sesion = abrir_sitio(clave, SESIONES)
        self._json(200, _publico(sesion))

    def _respuesta(self, sesion_id: str, cuerpo: bytes) -> None:
        carpeta, sesion = _cargar(sesion_id)
        data = json.loads(cuerpo.decode("utf-8"))
        responder(sesion, data["id"], data["accion"], data.get("valor"), data.get("nota") or "")
        _guardar(carpeta, sesion)
        self._json(200, _publico(sesion))

    def _respuestas(self, sesion_id: str, cuerpo: bytes) -> None:
        carpeta, sesion = _cargar(sesion_id)
        data = json.loads(cuerpo.decode("utf-8"))
        responder_lote(sesion, data.get("respuestas") or [])
        _guardar(carpeta, sesion)
        self._json(200, _publico(sesion))

    def _equipo(self, sesion_id: str, cuerpo: bytes) -> None:
        carpeta, sesion = _cargar(sesion_id)
        data = json.loads(cuerpo.decode("utf-8"))
        nombre = str(data.get("nombre") or "").strip()
        if not nombre:
            raise ValueError("Falta el nombre del equipo.")
        equipo = {"nombre": nombre[:40]}
        if data.get("poligono"):
            raw = data.get("aristas") or []
            if isinstance(raw, str):
                raw = [x.strip() for x in raw.replace(";", ",").split(",") if x.strip()]
            aristas = [float(x) for x in raw]
            if len(aristas) < 3:
                raise ValueError("El polígono necesita al menos 3 aristas (metros).")
            equipo["poligono"] = True
            equipo["aristas"] = aristas
            equipo["ancho"] = max(aristas)
            equipo["alto"] = max(aristas)
        else:
            equipo["ancho"] = float(data["ancho"])
            equipo["alto"] = float(data["alto"])
            equipo["poligono"] = False
        _ids_equipos(sesion)
        usados = {e.get("id") for e in sesion["equipos"]}
        n = len(sesion["equipos"])
        while f"eq{n}" in usados:
            n += 1
        equipo["id"] = f"eq{n}"
        sesion["equipos"].append(equipo)
        _guardar(carpeta, sesion)
        self._json(200, _publico(sesion))

    def _equipo_item(self, sesion_id: str, equipo_id: str) -> None:
        carpeta, sesion = _cargar(sesion_id)
        equipos = sesion.setdefault("equipos", [])
        ref = equipo_id
        idx = next((i for i, e in enumerate(equipos) if str(e.get("id")) == ref), None)
        if idx is None and ref.isdigit():
            numero = int(ref)
            if 0 <= numero < len(equipos):
                idx = numero
        if idx is None:
            raise ValueError("No está ese equipo.")
        quitado = equipos.pop(idx)
        pid = quitado.get("id")
        if pid and sesion.get("piezas"):
            sesion["piezas"] = [p for p in sesion["piezas"] if p.get("id") != pid]
        _guardar(carpeta, sesion)
        self._json(200, _publico(sesion))

    def _torre2(self, sesion_id: str, cuerpo: bytes) -> None:
        carpeta, sesion = _cargar(sesion_id)
        data = json.loads(cuerpo.decode("utf-8")) if cuerpo else {}
        if data.get("accion") == "quitar":
            quitar_segunda_torre(sesion)
        else:
            agregar_segunda_torre(sesion)
        _guardar(carpeta, sesion)
        self._json(200, _publico(sesion))

    def _torre_equipo(self, sesion_id: str, cuerpo: bytes) -> None:
        carpeta, sesion = _cargar(sesion_id)
        data = json.loads(cuerpo.decode("utf-8"))
        tipo = str(data.get("tipo") or "").lower().strip()
        if tipo not in ("mw", "rf", "soporte"):
            raise ValueError("Tipo debe ser mw, rf o soporte.")
        pata = str(data.get("pata") or "A").upper().replace("PATA", "").strip()
        if pata not in ("A", "B", "C"):
            raise ValueError("La pata debe ser A, B o C.")
        torre_id = str(data.get("torre_id") or "1")
        if torre_id not in ("1", "2"):
            raise ValueError("torre_id debe ser 1 o 2.")
        if torre_id == "2" and not tiene_segunda_torre(sesion):
            raise ValueError("Primero agrega la segunda torre.")
        altura = float(data["altura"])
        if altura <= 0:
            raise ValueError("La altura debe ser mayor que 0.")
        nombres = {"mw": "MW", "rf": "RF", "soporte": "SOP. VACIO"}
        sesion.setdefault("torre_equipos", [])
        sesion["torre_equipos"].append({
            "id": f"t{torre_id}-te{len(sesion['torre_equipos']) + 1}",
            "tipo": tipo,
            "pata": pata,
            "torre_id": torre_id,
            "nombre": str(data.get("nombre") or nombres[tipo])[:24],
            "altura": altura,
        })
        _guardar(carpeta, sesion)
        self._json(200, _publico(sesion))

    def _torre_equipo_item(self, sesion_id: str, equipo_id: str, cuerpo: bytes) -> None:
        carpeta, sesion = _cargar(sesion_id)
        data = json.loads(cuerpo.decode("utf-8")) if cuerpo else {}
        equipos = sesion.setdefault("torre_equipos", [])
        if data.get("altura") is None:
            sesion["torre_equipos"] = [e for e in equipos if e.get("id") != equipo_id]
        else:
            altura = float(data["altura"])
            if altura <= 0:
                raise ValueError("La altura debe ser mayor que 0.")
            encontrado = False
            for equipo in equipos:
                if equipo.get("id") != equipo_id:
                    continue
                tid = str(equipo.get("torre_id") or "1")
                punta = altura_torre(sesion, tid)
                equipo["altura"] = altura
                equipo["en_punta"] = bool(punta and abs(altura - punta) < 0.05)
                if data.get("nombre"):
                    equipo["nombre"] = str(data["nombre"])[:24]
                encontrado = True
            if not encontrado:
                raise ValueError("No está ese equipo de torre.")
        _guardar(carpeta, sesion)
        self._json(200, _publico(sesion))

    def _preparar(self, sesion_id: str) -> None:
        carpeta, sesion = _cargar(sesion_id)
        preparar_ubicacion(sesion)
        _guardar(carpeta, sesion)
        self._json(200, _publico(sesion))

    def _ubicar(self, sesion_id: str, cuerpo: bytes) -> None:
        carpeta, sesion = _cargar(sesion_id)
        data = json.loads(cuerpo.decode("utf-8"))
        mover_ubicacion(sesion, data.get("piezas") or [], data.get("puerta") or {})
        _guardar(carpeta, sesion)
        self._json(200, _publico(sesion))

    def _exportar(self, sesion_id: str) -> None:
        carpeta, sesion = _cargar(sesion_id)
        nombres = exportar(sesion, carpeta)
        sesion["pdf"] = nombres
        _guardar(carpeta, sesion)
        self._json(200, _publico(sesion))


def _b64(texto: str) -> bytes:
    import base64
    if "," in texto[:80]:
        texto = texto.split(",", 1)[1]
    return base64.b64decode(texto)


def _a_png(nombre: str, raw: bytes) -> tuple[bytes, int, int]:
    sufijo = Path(nombre).suffix.lower()
    if sufijo == ".pdf":
        doc = pymupdf.open(stream=raw, filetype="pdf")
        pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(1.4, 1.4), alpha=False)
        return pix.tobytes("png"), pix.width, pix.height
    from io import BytesIO
    im = Image.open(BytesIO(raw)).convert("RGB")
    out = BytesIO()
    im.save(out, format="PNG")
    return out.getvalue(), im.width, im.height


def _ips_lan() -> list[str]:
    import socket
    ips = []
    try:
        nombre = socket.gethostname()
        for info in socket.getaddrinfo(nombre, None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127.") and ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    return ips


def main() -> None:
    SESIONES.mkdir(exist_ok=True)
    SITIOS.mkdir(exist_ok=True)
    httpd = ThreadingHTTPServer((HOST, PUERTO), App)
    local = f"http://127.0.0.1:{PUERTO}"
    print(f"Planos en {local}")
    for ip in _ips_lan():
        print(f"En la red: http://{ip}:{PUERTO}")
    print(f"Sitios guardados en {SITIOS}")
    webbrowser.open(local)
    httpd.serve_forever()


if __name__ == "__main__":
    main()

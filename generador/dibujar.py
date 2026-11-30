"""Dibujo en metros reales: DXF (ezdxf) y lámina PDF (PyMuPDF)."""

from __future__ import annotations

from dataclasses import dataclass, field

import ezdxf
import pymupdf

COLORES = {
    "negro": (7, (0, 0, 0)),
    "azul": (5, (0.12, 0.25, 0.85)),
    "rojo": (1, (0.85, 0.05, 0.08)),
    "amarillo": (2, (0.95, 0.75, 0.05)),
    "gris": (8, (0.35, 0.35, 0.35)),
}


@dataclass
class Trazo:
    lineas: list = field(default_factory=list)
    textos: list = field(default_factory=list)
    # (ruta, x, y, ancho, alto, voltear). x,y es la esquina inferior izquierda, en metros.
    imagenes: list = field(default_factory=list)

    def imagen(self, ruta, x, y, ancho, alto, voltear=False):
        self.imagenes.append((str(ruta), float(x), float(y), float(ancho), float(alto), bool(voltear)))

    def linea(self, x1, y1, x2, y2, color="negro", capa="0", grosor=0.0):
        self.lineas.append((x1, y1, x2, y2, color, capa, grosor))

    def poly(self, pts, color="negro", capa="0", cerrado=True, grosor=0.0):
        n = len(pts)
        ultimo = n if cerrado else n - 1
        for i in range(ultimo):
            a, b = pts[i], pts[(i + 1) % n]
            self.linea(a[0], a[1], b[0], b[1], color, capa, grosor)

    def rect(self, x, y, w, h, color="negro", capa="0", grosor=0.0):
        self.poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], color, capa, grosor=grosor)

    def texto(self, x, y, texto, alto=0.25, color="negro", capa="TEXTO", rot=0, centro=False):
        self.textos.append((x, y, texto, alto, color, capa, rot, centro))

    def cota_h(self, x1, x2, y_base, y_cota, texto, capa="COTA"):
        self.linea(x1, y_base, x1, y_cota, "gris", capa)
        self.linea(x2, y_base, x2, y_cota, "gris", capa)
        self.linea(x1, y_cota, x2, y_cota, "gris", capa)
        self._marca(x1, y_cota, capa)
        self._marca(x2, y_cota, capa)
        self.texto((x1 + x2) / 2, y_cota + 0.08, texto, 0.28, "negro", capa, centro=True)

    def cota_v(self, y1, y2, x_base, x_cota, texto, capa="COTA"):
        self.linea(x_base, y1, x_cota, y1, "gris", capa)
        self.linea(x_base, y2, x_cota, y2, "gris", capa)
        self.linea(x_cota, y1, x_cota, y2, "gris", capa)
        self._marca(x_cota, y1, capa)
        self._marca(x_cota, y2, capa)
        self.texto(x_cota + 0.08, (y1 + y2) / 2, texto, 0.28, "negro", capa, rot=90)

    def cota_alineada(self, p1, p2, offset, texto, capa="COTA"):
        x1, y1 = p1
        x2, y2 = p2
        dx, dy = x2 - x1, y2 - y1
        largo = (dx * dx + dy * dy) ** 0.5 or 1
        nx, ny = -dy / largo * offset, dx / largo * offset
        a, b = (x1 + nx, y1 + ny), (x2 + nx, y2 + ny)
        self.linea(x1, y1, a[0], a[1], "gris", capa)
        self.linea(x2, y2, b[0], b[1], "gris", capa)
        self.linea(a[0], a[1], b[0], b[1], "gris", capa)
        self._marca(a[0], a[1], capa)
        self._marca(b[0], b[1], capa)
        self.texto((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, texto, 0.28, "negro", capa, centro=True)

    def _marca(self, x, y, capa):
        d = 0.09
        self.linea(x - d, y - d, x + d, y + d, "gris", capa)


def guardar_dxf(trazo: Trazo, ruta: str) -> None:
    doc = ezdxf.new("R2018", units=6)
    doc.styles.add("Arial", font="arial.ttf")
    for nombre, (aci, _) in {
        "PREDIO": COLORES["negro"],
        "EQUIPO": COLORES["azul"],
        "TORRE": COLORES["azul"],
        "ENTRAMADO": COLORES["rojo"],
        "COTA": COLORES["gris"],
        "TEXTO": COLORES["negro"],
        "NORTE": COLORES["rojo"],
        "CAJETIN": COLORES["rojo"],
    }.items():
        doc.layers.add(nombre, color=aci)
    msp = doc.modelspace()
    for x1, y1, x2, y2, color, capa, _grosor in trazo.lineas:
        aci = COLORES[color][0]
        msp.add_line((x1, y1), (x2, y2), dxfattribs={"layer": capa, "color": aci})
    for x, y, texto, alto, color, capa, rot, centro in trazo.textos:
        aci = COLORES[color][0]
        msp.add_text(
            texto,
            height=alto,
            rotation=rot,
            dxfattribs={"layer": capa, "color": aci, "style": "Arial", "insert": (x, y)},
        )
    doc.saveas(ruta)


def guardar_pdf(trazo: Trazo, ruta: str, titulo: str, cajetin: list[tuple[str, str]], nota: str,
                exagerar_x: float = 1.0) -> None:
    xs = [p for ln in trazo.lineas for p in (ln[0], ln[2])]
    ys = [p for ln in trazo.lineas for p in (ln[1], ln[3])]
    for _ruta, ix, iy, iw, ih, _voltear in trazo.imagenes:
        xs.extend((ix, ix + iw))
        ys.extend((iy, iy + ih))
    minx, maxx = min(xs), max(xs)
    miny, maxy = min(ys), max(ys)
    ancho = max(maxx - minx, 0.1) * exagerar_x
    alto = max(maxy - miny, 0.1)

    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    margen = 32
    draw_top = 28
    draw_bottom = 588
    zona_w = 612 - 2 * margen
    zona_h = draw_bottom - draw_top
    escala = min(zona_w / ancho, zona_h / alto)
    ox = margen + (zona_w - ancho * escala) / 2
    oy = draw_top + alto * escala

    def px(x, y):
        return pymupdf.Point(
            ox + (x - minx) * exagerar_x * escala,
            oy - (y - miny) * escala,
        )

    for origen, ix, iy, iw, ih, voltear in trazo.imagenes:
        p1 = px(ix, iy + ih)
        p2 = px(ix + iw, iy)
        rect = pymupdf.Rect(min(p1.x, p2.x), min(p1.y, p2.y), max(p1.x, p2.x), max(p1.y, p2.y))
        page.insert_image(rect, filename=_png_para_pdf(origen, voltear), keep_proportion=False)

    shape = page.new_shape()
    for x1, y1, x2, y2, color, _capa, _g in trazo.lineas:
        shape.draw_line(px(x1, y1), px(x2, y2))
        rgb = COLORES[color][1]
        shape.finish(color=rgb, width=0.7 if color != "gris" else 0.4)
    shape.commit()

    for x, y, texto, alto, color, _capa, rot, centro in trazo.textos:
        pt = px(x, y)
        fs = alto * escala * 0.85
        if alto >= 0.24:
            fs = max(6, min(11, fs))
        else:
            fs = max(3.2, min(10, fs))
        if centro:
            pt = pymupdf.Point(pt.x - fs * len(texto) * 0.22, pt.y)
        page.insert_text(
            pt,
            texto,
            fontsize=fs,
            fontname="helv",
            color=COLORES[color][1],
            rotate=rot,
        )

    page.insert_text(pymupdf.Point(32, 608), titulo, fontsize=10, fontname="hebo", color=(0, 0, 0))
    page.insert_textbox(pymupdf.Rect(32, 618, 300, 780), nota, fontsize=7, fontname="helv", color=(0.25, 0.25, 0.25), align=0)
    _cajetin(page, cajetin)
    doc.save(ruta, deflate=True, garbage=3)
    doc.close()


def _png_para_pdf(ruta: str, voltear: bool) -> str:
    """Versión a tamaño de hoja, volteada si el equipo va en la pata izquierda."""
    from pathlib import Path
    from PIL import Image
    cache = Path(__file__).resolve().parents[1] / ".cache_simbolos"
    cache.mkdir(exist_ok=True)
    origen = Path(ruta)
    destino = cache / f"{origen.stem}{'_izq' if voltear else ''}_pdf.png"
    if not destino.is_file() or destino.stat().st_mtime < origen.stat().st_mtime:
        im = Image.open(origen)
        if voltear:
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        im.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
        im.save(destino, format="PNG", optimize=True)
    return str(destino)


def _cajetin(page: pymupdf.Page, filas: list[tuple[str, str]]) -> None:
    x0, y0, x1, y1 = 312, 604, 580, 776
    shape = page.new_shape()
    shape.draw_rect(pymupdf.Rect(x0, y0, x1, y1))
    shape.finish(color=(0.8, 0.05, 0.08), width=1.4)
    shape.commit()
    y = y0 + 14
    for etiqueta, valor in filas:
        page.insert_text(pymupdf.Point(x0 + 8, y), etiqueta, fontsize=6, fontname="helv", color=(0.35, 0.35, 0.35))
        page.insert_text(pymupdf.Point(x0 + 110, y), valor, fontsize=7.5, fontname="hebo", color=(0, 0, 0.45))
        y += 11.5

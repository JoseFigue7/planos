"""Elevación con las imágenes de material/, a la escala de la torre.

Torre.png (o monopole.png) es el fuste. Si hay un sector RF en cada pata y a la
misma altura, se usa avionRF.png. Si no, RF.png. El soporte vacío es soporte.png
y la microonda es mw.png. Esos tres miran a la derecha: en la pata izquierda de
la cara se voltean.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import Image

from dibujar import Trazo

MATERIAL = Path(__file__).resolve().parents[1] / "material"

# Medidas tomadas del dibujo (px del PNG original).
# El avión: centros de los tres sectores y alto del panel.
AVION_CENTROS = (698.0, 4174.0, 7882.0)
AVION_PANEL_ALTO = 5190.0
AVION_PANEL_CENTRO_Y = 3053.0
# RF.png: borde del anclaje (izquierda) y centro vertical del panel azul.
RF_ANCLA = (108.0, 4481.5)
RF_PANEL_ALTO = 6219.0
RF_TUBO_ALTO = 9023.0
# soporte.png: mismo herraje, sin panel. Anclaje a la izquierda, centro del tubo.
SOPORTE_ANCLA = (131.0, 4254.0)
SOPORTE_ALTO = 8321.0
# mw.png: abrazaderas a la izquierda, centro del plato.
MW_ANCLA = (11.0, 4100.0)
MW_PLATO_ALTO = 7873.0


def fotos_disponibles() -> bool:
    return (MATERIAL / "Torre.png").is_file() and (MATERIAL / "RF.png").is_file()


def elevacion_con_fotos(m: dict) -> Trazo | None:
    if not fotos_disponibles() or not m.get("torre_altura") or not m.get("torre_base"):
        return None
    tipo = m.get("tipo_torre") or "autosoportada"
    archivo = "monopole.png" if tipo == "monopolo" and (MATERIAL / "monopole.png").is_file() else "Torre.png"
    t = Trazo()
    h = float(m["torre_altura"])
    base = float(m["torre_base"])
    cal = _calibrar(MATERIAL / "Torre.png")
    equipo_m = _tamanos(h, cal)
    cara = _cara_de(MATERIAL / archivo)
    accesorios = list(m.get("torre_equipos") or [])
    avion_alt, omitir = _avion(accesorios)
    ancho_graf = cara.ancho_px * (h / cara.alto_util)
    separacion = max(3.0, ancho_graf * 0.45)
    centros = [ancho_graf * 0.55, ancho_graf * 0.55 + ancho_graf + separacion]
    pares = (("A", "B"), ("B", "C"))
    for centro, (izq, der) in zip(centros, pares):
        etiquetas = _AntiSolape(h)
        _poner_torre(t, cara, centro, h)
        _cotas_torre(t, cara, centro, h, base, izq, der)
        if avion_alt is not None and (MATERIAL / "avionRF.png").is_file():
            _poner_avion(
                t, cara, centro, h, avion_alt, equipo_m["avion"],
                _nombre_avion(accesorios, omitir), etiquetas,
            )
        for acc in accesorios:
            if acc.get("id") in omitir:
                continue
            pata = str(acc.get("pata") or "A").upper().replace("PATA", "").strip()
            if pata == izq:
                lado = "izq"
            elif pata == der:
                lado = "der"
            else:
                continue
            _poner_equipo(t, cara, centro, h, acc, lado, equipo_m, etiquetas)
    return t


class _AntiSolape:
    """Desplaza levemente etiquetas cercanas para que no se pisen."""

    def __init__(self, altura_torre: float):
        self.altura = altura_torre
        self.puestos: list[tuple[float, float, float]] = []  # x, y_centro, alto_bloque

    def y_libre(self, x: float, y: float, alto_bloque: float) -> float:
        paso = alto_bloque * 1.35
        yy = y
        for _ in range(16):
            if not any(
                abs(px - x) < self.altura * 0.35 and abs(py - yy) < (alto_bloque + ph) * 0.55
                for px, py, ph in self.puestos
            ):
                break
            yy -= paso
        self.puestos.append((x, yy, alto_bloque))
        return yy


class _Cara:
    def __init__(self, ruta, ancho_px, alto_px, y_base, y_punta, centro_px, perfil, borde_der=None):
        self.ruta = ruta
        self.ancho_px = ancho_px
        self.alto_px = alto_px
        self.y_base = y_base
        self.y_punta = y_punta
        self.centro_px = centro_px
        self.perfil = perfil  # (y, x0, x1) de las patas, de arriba hacia abajo
        self.borde_der = borde_der if borde_der is not None else max(p[2] for p in perfil)

    @property
    def alto_util(self) -> float:
        return max(1.0, self.y_base - self.y_punta)


def _calibrar(ruta: Path) -> dict:
    """Ancho de la punta y alto del fuste, para fijar el tamaño de los equipos."""
    cara = _cara_de(ruta)
    # Ancho estable en el primer tramo del fuste (la plataforma de las antenas).
    techo = cara.y_punta + 0.08 * cara.alto_util
    anchos = [x1 - x0 for y, x0, x1 in cara.perfil if cara.y_punta <= y <= techo]
    punta = sorted(anchos)[len(anchos) // 2] if anchos else 300
    return {"punta_px": punta, "alto_px": cara.alto_util}


def _tamanos(altura_torre: float, cal: dict) -> dict:
    """Metros por pixel de cada símbolo, salidos del avión apoyado en la punta."""
    m_por_px = altura_torre / cal["alto_px"]
    ancho_punta = cal["punta_px"] * m_por_px
    claro = AVION_CENTROS[2] - AVION_CENTROS[0]
    s_avion = ancho_punta / claro
    alto_panel = AVION_PANEL_ALTO * s_avion
    s_rf = alto_panel / RF_PANEL_ALTO
    s_soporte = s_rf * (RF_TUBO_ALTO / SOPORTE_ALTO)
    s_mw = alto_panel / MW_PLATO_ALTO
    # El avión se dibuja un 20 % más grande que el ancho de la cara en la punta.
    return {"avion": s_avion * 1.2, "rf": s_rf, "soporte": s_soporte, "mw": s_mw}


@lru_cache(maxsize=4)
def _cara_de(ruta: Path) -> _Cara:
    im = Image.open(ruta).convert("RGBA")
    w, h = im.size
    paso = 4
    chica = im.resize((max(1, w // paso), max(1, h // paso)), Image.Resampling.BOX)
    pix = chica.load()
    perfil = []
    sw, sh = chica.size
    for y in range(sh):
        x0 = x1 = None
        for x in range(sw):
            r, g, b, a = pix[x, y]
            if a > 20 and not (r > 245 and g > 245 and b > 245):
                x0 = x
                break
        if x0 is None:
            continue
        for x in range(sw - 1, -1, -1):
            r, g, b, a = pix[x, y]
            if a > 20 and not (r > 245 and g > 245 and b > 245):
                x1 = x
                break
        perfil.append((y * paso, x0 * paso, x1 * paso))
    borde_der = max((p[2] for p in perfil), default=w)
    patas = _perfil_patas(im)
    if _patas_utiles(patas, h):
        perfil = _sin_piso(patas)
        y_negro = _punta_negra(im, perfil[0][0], perfil[-1][0])
        if y_negro is not None:
            perfil = [p for p in perfil if p[0] >= y_negro] or perfil
        perfil = _con_placas(im, perfil)
    else:
        perfil = _sin_piso(perfil)
    y_base, x0b, x1b = perfil[-1]
    base_w = x1b - x0b
    y_punta = next(y for y, x0, x1 in perfil if (x1 - x0) > max(8.0, base_w * 0.12))
    centro = (x0b + x1b) / 2
    return _Cara(ruta, w, h, y_base, y_punta, centro, tuple(perfil), borde_der)


def _acero(r: int, g: int, b: int, a: int) -> bool:
    if a < 30:
        return False
    if r < 70 and g < 70 and b < 70:
        return True
    if r > 140 and g < 105 and b < 105:
        return True
    return False


def _placa(r: int, g: int, b: int, a: int) -> bool:
    return a > 30 and r > 180 and g > 150 and b < 90


def _patas_utiles(patas: list, alto_img: int) -> bool:
    if len(patas) < 40:
        return False
    alto = patas[-1][0] - patas[0][0]
    arriba = patas[0][2] - patas[0][1]
    abajo = patas[len(patas) // 3][2] - patas[len(patas) // 3][1]
    return alto > alto_img * 0.7 and abajo > arriba * 1.4


def _punta_negra(im: Image.Image, y0: int, y1: int) -> int | None:
    """Fila donde empieza la última sección negra, debajo de la luz."""
    pix = im.load()
    w = im.size[0]
    for y in range(int(y0), int(y1), 2):
        xs = [
            x for x in range(0, w, 2)
            if pix[x, y][3] > 30 and pix[x, y][0] < 55 and pix[x, y][1] < 55 and pix[x, y][2] < 55
        ]
        if len(xs) > 25 and xs[-1] - xs[0] > 140:
            return y
    return None


def _perfil_patas(im: Image.Image) -> list:
    """Bordes de las patas, de la última sección negra hasta las placas.

    No cuenta la luz ni el pararrayos de arriba, ni el terreno de abajo.
    El ancho crece hacia la base.
    """
    w, h = im.size
    pix = im.load()
    perfil = []
    for y in range(0, h, 4):
        xs = [x for x in range(0, w, 2) if _acero(*pix[x, y])]
        if len(xs) < 6:
            continue
        grupos = [[xs[0]]]
        for x in xs[1:]:
            if x - grupos[-1][-1] > 16:
                grupos.append([x])
            else:
                grupos[-1].append(x)
        izq = grupos[0][0]
        der = grupos[-1][-1]
        if der - izq < 80:
            continue
        perfil.append((y, izq, der))
    return perfil


def _con_placas(im: Image.Image, perfil: list) -> list:
    """Ensancha el pie con las placas amarillas, sin tocar el terreno."""
    if not perfil:
        return perfil
    pix = im.load()
    h = im.size[1]
    w = im.size[0]
    y_pie = perfil[-1][0]
    x0, x1 = perfil[-1][1], perfil[-1][2]
    for y in range(max(0, y_pie - 36), min(h, y_pie + 24)):
        xs = [x for x in range(0, w, 2) if _placa(*pix[x, y])]
        if len(xs) > 8 and xs[-1] - xs[0] < (x1 - x0) * 1.8:
            x0 = min(x0, xs[0])
            x1 = max(x1, xs[-1])
    perfil = list(perfil)
    perfil[-1] = (y_pie, x0, x1)
    return perfil


def _sin_piso(perfil: tuple) -> list:
    """El fuste, sin el terreno ni la placa que se abren al pie."""
    if len(perfil) < 8:
        return list(perfil)
    n = len(perfil)
    muestra = sorted(p[2] - p[1] for p in perfil[n // 5 : n * 4 // 5])
    media = muestra[len(muestra) // 2] or 1
    y0 = perfil[0][0]
    y1 = perfil[-1][0]
    corte = len(perfil)
    for i in range(1, len(perfil)):
        ahora = perfil[i][2] - perfil[i][1]
        abajo = perfil[i][0] > y0 + 0.72 * (y1 - y0)
        if abajo and ahora > media * 2.15:
            corte = i
            break
    return list(perfil[:corte])


def _poner_torre(t: Trazo, cara: _Cara, centro: float, altura: float) -> None:
    s = altura / cara.alto_util
    x = centro + (0 - cara.centro_px) * s
    y = 0 - ((cara.alto_px - 1) - cara.y_base) * s
    t.imagen(cara.ruta, x, y, cara.ancho_px * s, cara.alto_px * s)


def _cotas_torre(t: Trazo, cara: _Cara, centro: float, altura: float, base: float, izq: str, der: str) -> None:
    s = altura / cara.alto_util
    x0, x1 = _bordes(cara, cara.y_punta)
    izq_x = centro + (x0 - cara.centro_px) * s
    der_x = centro + (x1 - cara.centro_px) * s
    alto_txt = max(0.32, altura * 0.016)
    t.texto(izq_x - altura * 0.16, altura + altura * 0.025, f"PATA {izq}", alto_txt, "negro", "TEXTO", centro=True)
    t.texto(der_x + altura * 0.16, altura + altura * 0.025, f"PATA {der}", alto_txt, "negro", "TEXTO", centro=True)
    bx0, bx1 = _bordes(cara, cara.y_base)
    t.cota_h(
        centro + (bx0 - cara.centro_px) * s,
        centro + (bx1 - cara.centro_px) * s,
        -altura * 0.012,
        -altura * 0.05,
        f"{base:.2f}",
    )
    borde = centro + (cara.borde_der - cara.centro_px) * s
    t.cota_v(0, altura, borde + altura * 0.015, borde + altura * 0.05, f"{altura:.2f}")


def _poner_avion(
    t: Trazo, cara: _Cara, centro: float, altura: float, alt: float, s: float,
    etiqueta: str, anti: _AntiSolape | None = None,
) -> None:
    im = Image.open(MATERIAL / "avionRF.png")
    w, h = im.size
    ax = (AVION_CENTROS[0] + AVION_CENTROS[2]) / 2
    ay = AVION_PANEL_CENTRO_Y
    _imagen_anclada(t, MATERIAL / "avionRF.png", w, h, ax, ay, centro, alt, s, False)
    derecha = centro + (w - ax) * s
    _etiqueta_equipo(
        t, _x_etiqueta(derecha, True, etiqueta, alt, altura), alt, etiqueta, altura, anti,
    )


def _poner_equipo(
    t: Trazo, cara: _Cara, centro: float, altura: float, acc: dict, lado: str,
    equipo_m: dict, anti: _AntiSolape | None = None,
) -> None:
    tipo = str(acc.get("tipo") or "rf").lower()
    alt = float(acc.get("altura") or 0)
    if alt <= 0:
        return
    alt = min(alt, altura)
    nombre = {"rf": "RF.png", "mw": "mw.png", "soporte": "soporte.png"}.get(tipo)
    if not nombre or not (MATERIAL / nombre).is_file():
        return
    ancla = {"rf": RF_ANCLA, "mw": MW_ANCLA, "soporte": SOPORTE_ANCLA}[tipo]
    s = equipo_m[tipo if tipo != "rf" else "rf"]
    im = Image.open(MATERIAL / nombre)
    y_px = _y_de_altura(cara, alt, altura)
    x0, x1 = _bordes(cara, y_px)
    m_px = altura / cara.alto_util
    if lado == "der":
        mx = centro + (x1 - cara.centro_px) * m_px
        voltear = False
    else:
        mx = centro + (x0 - cara.centro_px) * m_px
        voltear = True
    w, h_px = im.size
    ax = ancla[0]
    if voltear:
        ax = (w - 1) - ax
    _imagen_anclada(t, MATERIAL / nombre, w, h_px, ancla[0], ancla[1], mx, alt, s, voltear)
    borde = (mx - ax * s) if voltear else (mx + (w - ax) * s)
    etiqueta = str(acc.get("nombre") or tipo.upper())
    _etiqueta_equipo(
        t, _x_etiqueta(borde, not voltear, etiqueta, alt, altura), alt, etiqueta, altura, anti,
    )


def _imagen_anclada(t, ruta, w, h, ax, ay, mx, my, s, voltear):
    if voltear:
        ax = (w - 1) - ax
    x = mx + (0 - ax) * s
    y = my - ((h - 1) - ay) * s
    t.imagen(ruta, x, y, w * s, h * s, voltear)


def _etiqueta_equipo(
    t: Trazo, x: float, alt: float, texto: str, altura_torre: float,
    anti: _AntiSolape | None = None,
) -> None:
    """Etiqueta junto al equipo: el nombre y, debajo, h=metros. Sin cota."""
    alto = max(0.30, altura_torre * 0.015)
    bloque = alto * 2.0
    yy = anti.y_libre(x, alt, bloque) if anti else alt
    t.texto(x, yy + alto * 0.45, str(texto), alto, "azul", "TEXTO")
    t.texto(x, yy - alto * 1.15, f"h={alt:.2f}", alto, "azul", "TEXTO")


def _x_etiqueta(borde: float, hacia_derecha: bool, texto: str, alt: float, altura_torre: float) -> float:
    alto = max(0.30, altura_torre * 0.015)
    ancho = max(len(str(texto)), len(f"h={alt:.2f}")) * alto * 0.55
    hueco = max(0.2, altura_torre * 0.01)
    if hacia_derecha:
        return borde + hueco
    return borde - hueco - ancho


def _nombre_avion(accesorios: list, ids: set) -> str:
    nombres = []
    for acc in accesorios:
        if acc.get("id") not in ids:
            continue
        nombre = str(acc.get("nombre") or "RF").strip() or "RF"
        if nombre not in nombres:
            nombres.append(nombre)
    return " / ".join(nombres) if nombres else "RF"


def _bordes(cara: _Cara, y: float) -> tuple[float, float]:
    perfil = cara.perfil
    if y <= perfil[0][0]:
        return perfil[0][1], perfil[0][2]
    if y >= perfil[-1][0]:
        return perfil[-1][1], perfil[-1][2]
    for (y0, a0, b0), (y1, a1, b1) in zip(perfil, perfil[1:]):
        if y0 <= y <= y1:
            u = 0 if y1 == y0 else (y - y0) / (y1 - y0)
            return a0 + (a1 - a0) * u, b0 + (b1 - b0) * u
    return perfil[-1][1], perfil[-1][2]


def _y_de_altura(cara: _Cara, alt: float, altura: float) -> float:
    alt = min(max(alt, 0.0), altura)
    return cara.y_base - (alt / altura) * cara.alto_util


def _avion(accesorios: list) -> tuple[float | None, set]:
    """Si A, B y C tienen un RF a la misma altura, ese trío es el avión."""
    rfs = [a for a in accesorios if str(a.get("tipo") or "").lower() == "rf"]
    for base in rfs:
        alt = float(base.get("altura") or 0)
        grupo = [
            a for a in rfs
            if abs(float(a.get("altura") or 0) - alt) <= 0.15
        ]
        por_pata = {}
        for a in grupo:
            pata = str(a.get("pata") or "").upper().replace("PATA", "").strip()
            por_pata.setdefault(pata, a)
        if {"A", "B", "C"} <= set(por_pata):
            ids = {por_pata[p].get("id") for p in ("A", "B", "C")}
            media = sum(float(por_pata[p].get("altura") or 0) for p in ("A", "B", "C")) / 3
            return media, ids
    return None, set()

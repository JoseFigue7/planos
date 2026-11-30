"""Plano PA-CH-1036 a partir del croquis, con las reglas de resolver.py.

La lectura de la foto la hace una persona (o el asistente). Este programa
decide qué número se dibuja, qué tramo se calcula y qué queda solo como duda.
No abre TORRES.dwg.
"""

from __future__ import annotations

import json
from pathlib import Path

from dibujar import Trazo, guardar_dxf, guardar_pdf
from resolver import cerrar_cadena, escrita, estimar_con_proporcion

SALIDA = Path(__file__).resolve().parents[1] / "salida"

CAJETIN_COMUN = [
    ("PROYECTO", "SEGUNDA RONDA"),
    ("NOMBRE", "PTI MANTENIMIENTO"),
    ("DIRECCION", "ORILLAS DEL RIO"),
    ("CLAVE PROYECTO", "PTI"),
    ("SITIO", "TERRONAL A."),
    ("ACOTACION", "MTS"),
    ("REVISO", "DAVID ABREGO"),
    ("APROBO", "JUAN FIGUEROA"),
    ("DIBUJO", "JOSE FIGUEROA"),
    ("FECHA", "NOVIEMBRE 2026"),
]


def decidir() -> dict:
    predio_ancho = escrita("Ancho del predio", 10.00, "Cota del croquis, repetida en el plano entregado.")
    predio_alto = escrita("Fondo del predio", 12.00, "Cota del croquis y del plano entregado.")
    plinto_ancho = escrita("Ancho del plinto de CWP", 2.40, "Cota sobre el rectángulo que contiene los dos CWP.")
    plinto_alto = escrita("Fondo del plinto de CWP", 3.15, "Cota sobre el mismo rectángulo.")
    cwp_ancho = escrita("Ancho de cada CWP", 0.68, "Cota entre los dos bloques. El PDF mide 0.69 m de ancho.")
    cwp_alto = escrita("Alto de cada CWP", 1.30, "Cota del bloque. El PDF mide 1.31 m de alto.")
    torre_base = escrita("Lado de la torre en planta", 3.96, "Cota sobre la cara de la torre. La punta no se acota.")
    paredilla_largo = escrita("Largo de la paredilla", 2.30, "Cota a lo largo del rectángulo rotulado Paredilla.")
    paredilla_ancho = escrita("Ancho de la paredilla", 1.20, "Lado corto del mismo rectángulo.")
    cuarto_ancho = escrita("Ancho del cuarto eléctrico", 1.80, "Cota superior del rectángulo rotulado Cuarto eléctrico.")
    cuarto_fondo = escrita("Fondo del cuarto eléctrico", 2.30, "Cota lateral de ese rectángulo.")
    sep_paredilla = escrita(
        "Separación paredilla a cuarto eléctrico",
        1.50,
        "Cota entre los dos rectángulos. Al lado también se lee 1.07 m; se usó 1.50.",
    )
    sep_torre = escrita(
        "Separación cuarto eléctrico a la torre",
        1.30,
        "Cota entre el cuarto eléctrico y la torre.",
    )

    desde_izquierda = escrita(
        "Separación del rectángulo de CWP al cerco izquierdo",
        1.90,
        "Raya horizontal del croquis, a la izquierda del rectángulo de 2.40 × 3.15. "
        "Va del cerco izquierdo del predio hasta ese rectángulo. En el PDF nuevo está en rojo.",
    )
    desde_arriba = estimar_con_proporcion(
        "Separación del plinto al límite superior",
        predio_alto,
        2.20 / 12.00,
        "El croquis no fija este desplazamiento con una cota clara. "
        "Se tomó la proporción del plano ya entregado:",
    )
    resto_derecha = __hueco("Tramo libre a la derecha del plinto")
    cerrar_cadena(predio_ancho, [desde_izquierda, plinto_ancho, resto_derecha])

    resto_abajo = __hueco("Tramo libre bajo el plinto")
    cerrar_cadena(predio_alto, [desde_arriba, plinto_alto, resto_abajo])

    torre_altura = escrita("Altura de la torre", 50.00, "Cota H=50.00 m. El ancho de la elevación es la base, 3.96 m.")

    dudas = [
        {
            "elemento": "1.07 m junto a la paredilla",
            "que_se_hizo": "No se usó.",
            "por_que": "Está al lado de la separación de 1.50 m y no se distingue si es otra distancia o la misma cota mal leída.",
        },
        {
            "elemento": "2.00 m y 7.00 m del croquis",
            "que_se_hizo": "No se usaron.",
            "por_que": "No cierran una cadena con el predio de 10.00 × 12.00. Si una de las dos es la buena, se cambia.",
        },
        {
            "elemento": "Entramado de la elevación",
            "que_se_hizo": "18 cruces de esquema, no un conteo de tramos reales.",
            "por_que": "Ni el croquis ni la cota H=50.00 dicen cada cuántos metros va el cruce.",
        },
    ]

    cotas = [
        predio_ancho, predio_alto, plinto_ancho, plinto_alto, cwp_ancho, cwp_alto,
        torre_base, torre_altura, paredilla_largo, paredilla_ancho,
        cuarto_ancho, cuarto_fondo, sep_paredilla, sep_torre,
        desde_izquierda, desde_arriba, resto_derecha, resto_abajo,
    ]
    return {
        "sitio": "PA-CH-1036",
        "cotas": [c.__dict__ for c in cotas],
        "dudas": dudas,
        "geometria": {
            "predio": (predio_ancho.metros, predio_alto.metros),
            "plinto": (desde_izquierda.metros, predio_alto.metros - desde_arriba.metros - plinto_alto.metros,
                       plinto_ancho.metros, plinto_alto.metros),
            "cwp": (cwp_ancho.metros, cwp_alto.metros),
            "torre_base": torre_base.metros,
            "torre_altura": torre_altura.metros,
            "paredilla": (paredilla_ancho.metros, paredilla_largo.metros),
            "cuarto": (cuarto_ancho.metros, cuarto_fondo.metros),
            "sep_paredilla": sep_paredilla.metros,
            "sep_torre": sep_torre.metros,
        },
    }


def __hueco(nombre: str):
    from resolver import Cota
    return Cota(nombre, None, "calculada", 0.0, "Aún sin calcular.")


def _cwp(trazo: Trazo, x, y, w, h):
    trazo.rect(x, y, w, h, "azul", "EQUIPO")
    trazo.texto(x + w / 2, y + h / 2, "CWP", 0.22, "azul", "EQUIPO", centro=True)


def planta(g: dict) -> Trazo:
    t = Trazo()
    ancho, alto = g["predio"]
    t.rect(0, 0, ancho, alto, "azul", "PREDIO", grosor=0.4)
    px, py, pw, ph = g["plinto"]
    t.rect(px, py, pw, ph, "azul", "EQUIPO")
    cw, ch = g["cwp"]
    # Posición interna sin cota: los dos bloques caben en el plinto y quedan
    # corridos, como en la lámina, no centrados.
    _cwp(t, px + 0.27, py + 0.39, cw, ch)
    _cwp(t, px + 1.37, py + 1.46, cw, ch)
    t.cota_h(px, px + pw, py + ph, py + ph + 0.45, "2.40")
    t.cota_v(py, py + ph, px + pw, px + pw + 0.55, "3.15")
    t.cota_h(px + 0.27, px + 0.27 + cw, py + 0.39 + ch, py + 0.39 + ch + 0.28, "0.68")
    t.cota_v(py + 0.39, py + 0.39 + ch, px + 0.27, px + 0.27 - 0.35, "1.30")

    # Base de la torre con la orientación del plano entregado (no alineada a los ejes).
    # El lado se fuerza a la cota 3.96 m; la posición es la del PDF de referencia.
    base = _triangulo((4.78, 3.78), (8.28, 2.74), (7.23, 6.64), g["torre_base"])
    _torre_planta(t, base)
    t.cota_alineada(base[0], base[1], -0.55, "3.96")
    _paredilla_y_cuarto(t, g, base)

    # La cota roja es la que hay que confirmar: cerco izquierdo → rectángulo de los CWP.
    y_roja = alto + 0.40
    t.linea(0, alto, 0, y_roja, "rojo", "COTA")
    t.linea(px, alto, px, y_roja, "rojo", "COTA")
    t.linea(0, y_roja, px, y_roja, "rojo", "COTA")
    t.texto(px / 2, y_roja + 0.08, "1.90 ?", 0.28, "rojo", "COTA", centro=True)

    t.cota_h(0, ancho, alto, alto + 1.25, "10.00")
    t.cota_v(0, alto, ancho, ancho + 1.15, "12.00")
    _norte(t, -1.55, 4.2)
    return t


def _paredilla_y_cuarto(t: Trazo, g: dict, torre):
    """Paredilla al norte del cuarto; el cuarto queda al oeste de la torre."""
    pa, pl = g["paredilla"]
    ca, cf = g["cuarto"]
    oeste = min(torre, key=lambda p: p[0])
    cx = oeste[0] - g["sep_torre"] - ca
    cy = oeste[1] - cf / 2
    cx = max(0.15, cx)
    cy = max(0.30, cy)
    t.rect(cx, cy, ca, cf, "azul", "EQUIPO")
    t.texto(cx + ca / 2, cy + cf / 2, "ELECTRICO", 0.16, "azul", "EQUIPO", centro=True)
    t.cota_h(cx, cx + ca, cy + cf, cy + cf + 0.28, "1.80")
    t.cota_v(cy, cy + cf, cx + ca, cx + ca + 0.35, "2.30")
    t.cota_h(cx + ca, oeste[0], cy + cf / 2, cy + cf / 2, "1.30")

    px = 0.15
    py = cy + cf + g["sep_paredilla"]
    t.rect(px, py, pa, pl, "azul", "EQUIPO")
    t.texto(px + pa / 2, py + pl / 2, "PAREDILLA", 0.14, "azul", "EQUIPO", centro=True)
    t.cota_v(py, py + pl, px + pa, px + pa + 0.35, "2.30")
    t.cota_h(px, px + pa, py, py - 0.32, "1.20")
    t.cota_v(cy + cf, py, px, px - 0.35, "1.50")


def _triangulo(a, b, punta_ref, lado: float):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    largo = (dx * dx + dy * dy) ** 0.5
    ux, uy = dx / largo * lado, dy / largo * lado
    b2 = (ax + ux, ay + uy)
    # Giro de 60 grados hacia el lado donde está la punta de referencia.
    import math
    ang = math.radians(60)
    candidatos = []
    for signo in (1, -1):
        ca, sa = math.cos(signo * ang), math.sin(signo * ang)
        candidatos.append((ax + ux * ca - uy * sa, ay + ux * sa + uy * ca))
    rx, ry = punta_ref
    punta = min(candidatos, key=lambda p: (p[0] - rx) ** 2 + (p[1] - ry) ** 2)
    return (a, b2, punta)


def _torre_planta(t: Trazo, verts):
    t.poly(verts, "azul", "TORRE", cerrado=True)
    cx = sum(p[0] for p in verts) / 3
    cy = sum(p[1] for p in verts) / 3
    interior = [((cx + (p[0] - cx) * 0.45), (cy + (p[1] - cy) * 0.45)) for p in verts]
    t.poly(interior, "azul", "TORRE", cerrado=True)
    for p in verts:
        t.linea(cx, cy, p[0], p[1], "azul", "TORRE")
        t.rect(p[0] - 0.22, p[1] - 0.22, 0.44, 0.44, "azul", "TORRE")
        t.rect(p[0] - 0.10, p[1] - 0.10, 0.20, 0.20, "azul", "TORRE")


def _norte(t: Trazo, x, y):
    t.poly([(x, y + 0.85), (x - 0.28, y), (x + 0.28, y)], "amarillo", "NORTE")
    t.linea(x, y + 0.15, x, y + 0.7, "rojo", "NORTE")
    t.texto(x + 0.08, y + 0.95, "N", 0.28, "rojo", "NORTE")


def elevacion(g: dict) -> Trazo:
    t = Trazo()
    h = g["torre_altura"]
    base = g["torre_base"]
    _torre_elev(t, 0, 0, base, base, h, "PATA B", "PATA A")
    _torre_elev(t, base + 3.5, 0, base, base, h, "PATA A", "PATA C")
    return t


def _torre_elev(t: Trazo, x, y, base, punta, h, pata_izq, pata_der, paneles=18):
    def ancho(frac):
        return base + (punta - base) * frac

    for i in range(paneles):
        f0, f1 = i / paneles, (i + 1) / paneles
        y0, y1 = y + h * f0, y + h * f1
        w0, w1 = ancho(f0), ancho(f1)
        x0i, x0d = x + (base - w0) / 2, x + (base + w0) / 2
        x1i, x1d = x + (base - w1) / 2, x + (base + w1) / 2
        t.linea(x0i, y0, x1d, y1, "rojo", "ENTRAMADO")
        t.linea(x0d, y0, x1i, y1, "rojo", "ENTRAMADO")
    w0, w1 = ancho(0), ancho(1)
    t.linea(x + (base - w0) / 2, y, x + (base - w1) / 2, y + h, "negro", "TORRE")
    t.linea(x + (base + w0) / 2, y, x + (base + w1) / 2, y + h, "negro", "TORRE")
    t.linea(x, y, x + base, y, "negro", "TORRE")
    xi, xd = x + (base - w1) / 2, x + (base + w1) / 2
    t.linea(xi, y + h, xd, y + h, "negro", "TORRE")
    t.texto(xi, y + h + 0.4, pata_izq, 0.35, "negro", "TEXTO")
    t.texto(xd, y + h + 0.4, pata_der, 0.35, "negro", "TEXTO")
    t.cota_v(y, y + h, x + base + 0.3, x + base + 1.1, "50.00")
    t.cota_h(x, x + base, y, y - 0.7, "3.96")


def main() -> None:
    SALIDA.mkdir(exist_ok=True)
    paquete = decidir()
    g = paquete["geometria"]
    guardar_dxf(planta(g), str(SALIDA / "PA-CH-1036-PLANTA.dxf"))
    guardar_dxf(elevacion(g), str(SALIDA / "PA-CH-1036-ELEVACION.dxf"))
    nota = "Cota escrita manda.  * calculada o estimada.  DXF en metros reales.  TORRES.dwg no se modifico."
    caj_p = CAJETIN_COMUN + [
        ("TITULO", "DISTRIBUCION DE EQUIPOS EN PLANTA"),
        ("ARCHIVO", "PA-CH-1036-PLANTA"),
        ("ESCALA", "SIN ESC."),
        ("CLAVE", "RF-01"),
    ]
    caj_e = CAJETIN_COMUN + [
        ("TITULO", "DISTRIBUCION DE EQUIPOS EN ELEVACION"),
        ("ARCHIVO", "PA-CH-1036-ELEVACION"),
        ("ESCALA", "ESC:100/75"),
        ("CLAVE", "RF-02"),
    ]
    guardar_pdf(
        planta(g),
        str(SALIDA / "PA-CH-1036-PLANTA.pdf"),
        "PLANO: DISTRIBUCION DE EQUIPOS EN PLANTA",
        caj_p,
        nota,
    )
    guardar_pdf(
        elevacion(g),
        str(SALIDA / "PA-CH-1036-ELEVACION.pdf"),
        "PLANO: DISTRIBUCION DE EQUIPOS EN ELEVACION",
        caj_e,
        nota + "  Ancho de elevacion = base 3.96 m. La punta no se acota. El entramado se ensancha solo para verlo.",
        exagerar_x=6,
    )
    ruta_json = SALIDA / "PA-CH-1036-decisiones.json"
    ruta_json.write_text(json.dumps(paquete, ensure_ascii=False, indent=2), encoding="utf-8")
    print(ruta_json)


if __name__ == "__main__":
    main()

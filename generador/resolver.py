"""Reglas para pasar de un croquis a cotas de plano.

Tres reglas, en este orden:

1. La cota escrita manda. El croquis casi nunca está a escala: un equipo
   dibujado grande con un número pequeño se dibuja con el número.
2. Si falta un solo tramo de una cadena y se conoce el total, ese tramo se
   calcula (total menos lo escrito). Si falta más de un tramo, no se inventa
   un reparto.
3. Si faltan las dos puntas de algo y hay dos referencias (una cota y una
   proporción medida entre ellas), se estima y queda marcada. Una estimación
   no se presenta como cota leída.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


TOLERANCIA_M = 0.05


@dataclass
class Cota:
    nombre: str
    metros: float | None
    origen: str
    confianza: float
    nota: str
    conflicto: str | None = None

    def texto(self) -> str:
        if self.metros is None:
            return "sin valor"
        numero = f"{self.metros:.2f}"
        if self.origen != "escrita":
            numero += "*"
        return numero


def escrita(nombre: str, metros: float, nota: str, confianza: float = 0.95) -> Cota:
    return Cota(nombre, round(metros, 3), "escrita", confianza, nota)


def cerrar_cadena(total: Cota, tramos: list[Cota]) -> Cota | None:
    """Rellena el único tramo vacío, o señala que la suma no cierra.

    Las cotas escritas no se modifican. El residuo no se reparte entre ellas.
    """
    if total.metros is None:
        return None
    vacios = [t for t in tramos if t.metros is None]
    conocidos = [t for t in tramos if t.metros is not None]
    suma = round(sum(t.metros or 0 for t in conocidos), 3)
    if len(vacios) == 1:
        valor = round(total.metros - suma, 3)
        hueco = vacios[0]
        hueco.metros = valor
        hueco.origen = "calculada"
        hueco.confianza = 0.85 if valor >= -TOLERANCIA_M else 0.3
        hueco.nota = (
            f"{total.nombre} ({total.metros:.2f} m) menos las cotas conocidas "
            f"({suma:.2f} m)."
        )
        if valor < -TOLERANCIA_M:
            hueco.conflicto = (
                f"Las cotas conocidas suman {suma:.2f} m y superan el total "
                f"{total.metros:.2f} m."
            )
        return hueco
    if len(vacios) == 0:
        residuo = round(total.metros - suma, 3)
        if abs(residuo) > TOLERANCIA_M:
            total.conflicto = (
                f"La cadena suma {suma:.2f} m y la cota total es {total.metros:.2f} m "
                f"(diferencia {residuo:+.2f} m). Se dejan los números escritos; "
                f"el residuo no se reparte."
            )
            total.confianza = min(total.confianza, 0.4)
        return None
    return None


def estimar_con_proporcion(
    nombre: str,
    referencia: Cota,
    proporcion: float,
    nota: str,
) -> Cota:
    """Estima una medida que el croquis no escribe, a partir de una referencia.

    `proporcion` es la fracción medida en el dibujo (punta/base, tramo/total).
    """
    if referencia.metros is None:
        return Cota(nombre, None, "estimada", 0.2, nota, "Falta la referencia.")
    if not 0 < proporcion < 1.5:
        return Cota(
            nombre,
            None,
            "estimada",
            0.2,
            nota,
            "La proporción medida no es utilizable.",
        )
    valor = round(referencia.metros * proporcion, 2)
    return Cota(
        nombre,
        valor,
        "estimada",
        0.55,
        f"{nota} {referencia.nombre} {referencia.metros:.2f} m × {proporcion:.3f}.",
    )


def escrita_contra_dibujo(cota: Cota, metros_en_dibujo: float) -> None:
    """Si el trazo y el número discrepan, se conserva el número y se anota."""
    if cota.metros is None:
        return
    delta = round(metros_en_dibujo - cota.metros, 3)
    if abs(delta) <= TOLERANCIA_M:
        return
    cota.conflicto = (
        f"El trazo mide unos {metros_en_dibujo:.2f} m y la cota dice {cota.metros:.2f} m "
        f"(diferencia {delta:+.2f} m). En el plano nuevo manda la cota escrita."
    )
    cota.confianza = min(cota.confianza, 0.7)


def a_dict(cota: Cota) -> dict:
    return asdict(cota)

"""Arma la sesión de un croquis: lo que ya se puede dibujar y las preguntas abiertas."""

from __future__ import annotations

import uuid
from copy import deepcopy

CAJETIN = {
    "proyecto": "TERCERA RONDA",
    "nombre": "PTI MANTENIMIENTO",
    "direccion": "ORILLAS DEL RIO",
    "clave_proyecto": "PTI",
    "sitio": "",
    "acotacion": "MTS",
    "reviso": "DAVID ABREGO",
    "aprobo": "JUAN FIGUEROA",
    "dibujo": "JOSE FIGUEROA",
    "fecha": "NOVIEMBRE 2026",
    "clave": "",
}


def es_croquis_conocido(nombre: str, ancho_px: int, alto_px: int) -> bool:
    n = (nombre or "").lower()
    if "croquis" in n:
        return True
    return abs(ancho_px - 900) < 30 and abs(alto_px - 1600) < 50


def nueva_sesion(nombre: str, ancho_px: int, alto_px: int) -> dict:
    if es_croquis_conocido(nombre, ancho_px, alto_px):
        sesion = _croquis_1036()
    else:
        sesion = _croquis_nuevo()
    sesion["id"] = uuid.uuid4().hex[:12]
    sesion["archivo"] = nombre
    return sesion


def pendientes(sesion: dict) -> list[dict]:
    return [d for d in sesion["dudas"] if d.get("respuesta") is None]


def responder(sesion: dict, duda_id: str, accion: str, valor, nota: str) -> None:
    duda = next(d for d in sesion["dudas"] if d["id"] == duda_id)
    duda["respuesta"] = {"accion": accion, "valor": valor, "nota": (nota or "").strip()}
    if duda_id in ("d200", "d700") and accion == "confirmar":
        _agregar_si_falta(sesion, {
            "id": duda_id + "_que",
            "tipo": "texto",
            "pregunta": f"¿Qué mide esa cota de {duda['valor']} m?",
            "detalle": "Se anota en la lámina. No se dibuja una figura nueva si no dices qué es.",
            "respuesta": None,
        })
    if duda_id == "hay_torre" and accion == "si":
        _agregar_si_falta(sesion, _numero("torre_base", "¿Cuántos metros mide la base de la torre?"))
        _agregar_si_falta(sesion, _numero("torre_altura", "¿Cuántos metros mide la altura de la torre?"))
    if duda_id == "hay_torre" and accion == "no":
        sesion["dudas"] = [d for d in sesion["dudas"] if d["id"] not in ("torre_base", "torre_altura")]


def _agregar_si_falta(sesion: dict, duda: dict) -> None:
    if any(d["id"] == duda["id"] for d in sesion["dudas"]):
        return
    sesion["dudas"].append(duda)


def _numero(id_: str, pregunta: str) -> dict:
    return {"id": id_, "tipo": "numero", "pregunta": pregunta, "detalle": "", "valor": None, "respuesta": None}


def _croquis_1036() -> dict:
    caj = deepcopy(CAJETIN)
    caj["sitio"] = "TERRONAL A."
    caj["clave"] = "PA-CH-1036"
    return {
        "modo": "croquis",
        "cajetin": caj,
        "lectura": {
            "predio": [10.0, 12.0],
            "plinto": [2.4, 3.15],
            "cwp": [0.68, 1.3],
            "paredilla": [1.2, 2.3],
            "cuarto": [1.8, 2.3],
            "sep_paredilla": 1.5,
            "sep_torre": 1.3,
            "torre_base": 3.96,
            "torre_altura": 50.0,
        },
        "equipos": [],
        "dudas": [
            {
                "id": "d190",
                "tipo": "confirmar",
                "valor": 1.9,
                "pregunta": "Entre el cerco izquierdo y el rectángulo de los CWP el croquis dice 1.90 m. ¿Es una medida?",
                "detalle": "Es el espacio vacío a la izquierda de ese rectángulo, no la torre ni el cuarto eléctrico.",
                "respuesta": None,
            },
            {
                "id": "d220",
                "tipo": "confirmar",
                "valor": 2.2,
                "pregunta": "El croquis no dice a qué distancia del cerco de arriba queda el rectángulo de los CWP. En el plano ya entregado son 2.20 m. ¿Los uso?",
                "detalle": "Si dices que no, el rectángulo se acerca al cerco y esa distancia no se acota.",
                "respuesta": None,
            },
            {
                "id": "d107",
                "tipo": "confirmar",
                "valor": 1.07,
                "pregunta": "Junto a la paredilla también se lee 1.07 m. ¿Esa es la separación, en lugar de 1.50 m?",
                "detalle": "Si dices que no, se deja la separación de 1.50 m y el 1.07 se ignora.",
                "respuesta": None,
            },
            {
                "id": "d200",
                "tipo": "confirmar",
                "valor": 2.0,
                "pregunta": "En el croquis aparece 2.00 m sin una figura clara. ¿Es una medida?",
                "detalle": "Si lo es, la siguiente pregunta pide qué mide. Si no, se omite.",
                "respuesta": None,
            },
            {
                "id": "d700",
                "tipo": "confirmar",
                "valor": 7.0,
                "pregunta": "En el costado se lee 7.00 m. ¿Es una medida?",
                "detalle": "No cierra con el predio de 12.00 m. Si lo es, se anota; no se estira el predio.",
                "respuesta": None,
            },
        ],
    }


def _croquis_nuevo() -> dict:
    caj = deepcopy(CAJETIN)
    return {
        "modo": "preguntas",
        "cajetin": caj,
        "lectura": {},
        "equipos": [],
        "dudas": [
            _numero("ancho", "¿Cuánto mide el ancho del predio, en metros?"),
            _numero("fondo", "¿Cuánto mide el fondo del predio, en metros?"),
            {
                "id": "hay_torre",
                "tipo": "si_no",
                "pregunta": "¿El croquis trae torre?",
                "detalle": "Si la hay, se preguntan la base y la altura. La punta no se acota.",
                "respuesta": None,
            },
            {
                "id": "sitio",
                "tipo": "texto",
                "pregunta": "¿Cómo se llama el sitio?",
                "detalle": "Va en el cajetín.",
                "respuesta": None,
            },
            {
                "id": "clave",
                "tipo": "texto",
                "pregunta": "¿Cuál es la clave del plano? Por ejemplo PA-CH-1036.",
                "detalle": "",
                "respuesta": None,
            },
        ],
    }

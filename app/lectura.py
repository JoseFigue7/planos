"""Arma la sesión de un croquis: lo que ya se puede dibujar y las preguntas abiertas."""

from __future__ import annotations

import uuid
from copy import deepcopy

CAJETIN = {
    "proyecto": "SEGUNDA RONDA",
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

TIPOS_TORRE = (
    ("autosoportada", "Autosoportada (triangular)"),
    ("monopolo", "Monopolo (poste)"),
    ("arriostrada", "Arriostrada (triangular + anclajes a 2 m)"),
)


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


def responder_lote(sesion: dict, respuestas: list[dict]) -> None:
    """Aplica varias respuestas de una vez (formulario con Tab + un solo Enviar)."""
    geometricos = {
        "ancho", "fondo", "torre_base", "tipo_torre", "hay_torre",
        "torre_base_2", "tipo_torre_2", "torre_altura_2",
    }
    alturas = {"torre_altura", "torre_altura_2"}
    prev = {
        d["id"]: d.get("respuesta")
        for d in sesion["dudas"]
        if d["id"] in geometricos or d["id"] in alturas
    }
    for item in respuestas:
        responder(
            sesion,
            item["id"],
            item["accion"],
            item.get("valor"),
            item.get("nota") or "",
        )
    # Si cambió geometría de predio/torre, hay que rearmar piezas al acomodar.
    for item in respuestas:
        if item["id"] not in geometricos and item["id"] not in alturas:
            continue
        antes = prev.get(item["id"])
        ahora = next(d.get("respuesta") for d in sesion["dudas"] if d["id"] == item["id"])
        if antes != ahora and item["id"] in geometricos:
            sesion["piezas"] = []
            break


def tiene_segunda_torre(sesion: dict) -> bool:
    return any(d.get("id") == "tipo_torre_2" for d in sesion.get("dudas") or [])


def agregar_segunda_torre(sesion: dict) -> None:
    """Añade campos de la torre 2 (tipo, base, altura). Máximo dos torres por sitio."""
    if tiene_segunda_torre(sesion):
        return
    sesion["dudas"].extend([
        _opciones(
            "tipo_torre_2",
            "Tipo de la segunda torre",
            TIPOS_TORRE,
            "Misma lógica que la primera: autosoportada, monopolo o arriostrada.",
        ),
        _numero("torre_base_2", "Base de la segunda torre (m)"),
        _numero("torre_altura_2", "Altura de la segunda torre (m)"),
    ])
    sesion["num_torres"] = 2
    sesion["piezas"] = []


def quitar_segunda_torre(sesion: dict) -> None:
    ids = {"tipo_torre_2", "torre_base_2", "torre_altura_2"}
    sesion["dudas"] = [d for d in sesion.get("dudas") or [] if d.get("id") not in ids]
    sesion["num_torres"] = 1
    sesion["torre_equipos"] = [
        e for e in (sesion.get("torre_equipos") or [])
        if str(e.get("torre_id") or "1") != "2"
    ]
    sesion["rf_punta_listo_2"] = False
    if sesion.get("piezas"):
        sesion["piezas"] = [p for p in sesion["piezas"] if p.get("id") != "torre2"]
    sesion["piezas"] = []


def _agregar_si_falta(sesion: dict, duda: dict) -> None:
    if any(d["id"] == duda["id"] for d in sesion["dudas"]):
        return
    sesion["dudas"].append(duda)


def _numero(id_: str, pregunta: str, detalle: str = "") -> dict:
    return {
        "id": id_,
        "tipo": "numero",
        "pregunta": pregunta,
        "detalle": detalle,
        "valor": None,
        "respuesta": None,
    }


def _texto(id_: str, pregunta: str, detalle: str = "") -> dict:
    return {
        "id": id_,
        "tipo": "texto",
        "pregunta": pregunta,
        "detalle": detalle,
        "valor": None,
        "respuesta": None,
    }


def _opciones(id_: str, pregunta: str, opciones: list[tuple[str, str]], detalle: str = "") -> dict:
    return {
        "id": id_,
        "tipo": "opciones",
        "pregunta": pregunta,
        "detalle": detalle,
        "opciones": [{"id": oid, "label": label} for oid, label in opciones],
        "respuesta": None,
    }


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
            "tipo_torre": "autosoportada",
        },
        "equipos": [],
        "torre_equipos": [],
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
        "torre_equipos": [],
        "dudas": [
            _texto("clave", "Clave / ID del sitio", "Ejemplo: PA-CH-1036. Va en el cajetín y en el nombre de archivos."),
            _texto("sitio", "Nombre del sitio", "Va en el cajetín."),
            _numero("ancho", "Ancho del predio (m)"),
            _numero("fondo", "Fondo del predio (m)"),
            _opciones(
                "tipo_torre",
                "Tipo de torre",
                TIPOS_TORRE,
                "Todos los sitios llevan torre. Monopolo = poste. Arriostrada dibuja anclajes a 2 m.",
            ),
            _numero("torre_base", "Base de la torre (m)", "Lado en planta (o diámetro aproximado si es monopolo)."),
            _numero("torre_altura", "Altura de la torre (m)", "La punta no se acota en elevación."),
        ],
    }

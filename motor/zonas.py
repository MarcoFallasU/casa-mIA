"""Zonas dibujadas sobre la imagen de la cámara (por ejemplo, alrededor de la puerta).

Cada zona es un polígono. Sirve para saber en qué zona está una persona
según la posición de sus pies.
"""
from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class Zona:
    nombre: str
    puntos: np.ndarray  # píxeles, forma (n, 2)


def crear_zonas(config_zonas: dict, ancho: int, alto: int) -> list[Zona]:
    """Pasa las zonas del config (fracciones de 0 a 1) a píxeles de la imagen.

    El orden se respeta: si un punto cae en dos zonas, gana la primera.
    """
    zonas = []
    for nombre, puntos in config_zonas.items():
        if len(puntos) < 3:
            raise ValueError(f"La zona '{nombre}' necesita al menos 3 puntos")
        pix = np.array([[x * ancho, y * alto] for x, y in puntos], dtype=np.float32)
        zonas.append(Zona(nombre, pix))
    return zonas


def zonas_que_toca(zonas: list[Zona], x: float, y: float) -> set[str]:
    """Nombres de todas las zonas que contienen el punto (puede ser ninguna)."""
    return {
        z.nombre
        for z in zonas
        if cv2.pointPolygonTest(z.puntos.reshape(-1, 1, 2), (float(x), float(y)), False) >= 0
    }


def zona_de(zonas: list[Zona], x: float, y: float) -> str | None:
    """Nombre de la zona que contiene el punto, o None si no está en ninguna."""
    for z in zonas:
        if cv2.pointPolygonTest(z.puntos.reshape(-1, 1, 2), (float(x), float(y)), False) >= 0:
            return z.nombre
    return None

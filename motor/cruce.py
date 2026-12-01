"""Lógica de cruce de línea. No usa IA ni video: solo geometría.

Recibe la posición de cada persona (con su número de seguimiento) y dice
cuándo cruzó la línea de la puerta y hacia qué lado.
"""
import math
from dataclasses import dataclass
from typing import Optional


@dataclass
class Linea:
    x1: float
    y1: float
    x2: float
    y2: float

    def distancia_con_signo(self, x: float, y: float) -> float:
        """Distancia en píxeles de un punto a la línea.

        Positiva a un lado, negativa al otro. Caminando de (x1, y1) hacia
        (x2, y2), el lado positivo es el de la derecha. Con una línea
        horizontal que va de izquierda a derecha, positivo = hacia abajo.
        """
        dx, dy = self.x2 - self.x1, self.y2 - self.y1
        largo = math.hypot(dx, dy)
        if largo == 0:
            raise ValueError("La línea tiene largo 0")
        return (dx * (y - self.y1) - dy * (x - self.x1)) / largo


class DetectorDeCruces:
    def __init__(self, linea: Linea, adentro: str = "positivo", margen_px: float = 20):
        if adentro not in ("positivo", "negativo"):
            raise ValueError("adentro debe ser 'positivo' o 'negativo'")
        self.linea = linea
        self.adentro_es_positivo = adentro == "positivo"
        self.margen_px = margen_px
        # Último lado en el que se vio claramente a cada persona (+1 o -1)
        self._lado: dict[int, int] = {}

    def actualizar(self, id_persona: int, x: float, y: float) -> Optional[str]:
        """Devuelve "entrada", "salida" o None.

        Solo cuenta cuando la persona estuvo claramente de un lado y pasa
        claramente al otro. Dentro del margen (zona de umbral) no decide nada,
        así que tocar la línea o quedarse en la puerta no cuenta.
        """
        d = self.linea.distancia_con_signo(x, y)
        if abs(d) < self.margen_px:
            return None

        lado = 1 if d > 0 else -1
        anterior = self._lado.get(id_persona)
        self._lado[id_persona] = lado

        if anterior is None or anterior == lado:
            return None

        paso_a_adentro = (lado == 1) == self.adentro_es_positivo
        return "entrada" if paso_a_adentro else "salida"

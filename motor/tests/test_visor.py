import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))

from cruce import DetectorDeCruces, Linea  # noqa: E402
from visor import dibujar  # noqa: E402


def detector():
    return DetectorDeCruces(Linea(20, 150, 300, 150), adentro="positivo", margen_px=20)


def test_dibujar_no_cambia_el_tamano_ni_toca_el_original():
    frame = np.zeros((300, 320, 3), dtype=np.uint8)
    img = dibujar(frame, detector(), [(1, 100, 40, 160, 120)], entradas=2, salidas=1, aviso="ENTRADA persona #1")
    assert img.shape == frame.shape
    assert frame.sum() == 0      # el cuadro original queda intacto
    assert img.sum() > 0         # y la copia sí tiene dibujos


def test_dibujar_con_zonas_sin_linea():
    from zonas import crear_zonas

    zonas = crear_zonas(
        {
            "amarilla": [[0.3, 0.4], [0.7, 0.4], [0.7, 0.5], [0.3, 0.5]],
            "rosa": [[0.3, 0.1], [0.7, 0.1], [0.7, 0.4], [0.3, 0.4]],
            "verde": [[0.3, 0.5], [0.7, 0.5], [0.7, 0.9], [0.3, 0.9]],
        },
        320,
        300,
    )
    frame = np.zeros((300, 320, 3), dtype=np.uint8)
    img = dibujar(frame, None, [(1, 140, 200, 180, 260)], 0, 0, zonas=zonas)
    assert img.shape == frame.shape
    assert frame.sum() == 0
    assert img.sum() > 0


def test_dibujar_sin_personas():
    frame = np.zeros((300, 320, 3), dtype=np.uint8)
    img = dibujar(frame, detector(), [], entradas=0, salidas=0)
    assert img.sum() > 0  # al menos la línea y los contadores

import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))

from captura import ANCHO_MAXIMO, hacer_captura  # noqa: E402


def leer(jpg: bytes) -> np.ndarray:
    return cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)


def test_devuelve_un_jpeg():
    frame = np.full((480, 640, 3), 90, dtype=np.uint8)
    jpg = hacer_captura(frame, (100, 100, 200, 300), "entrada")
    assert jpg[:2] == b"\xff\xd8"
    assert leer(jpg).shape == (480, 640, 3)   # pequeña: no se cambia el tamaño


def test_una_imagen_grande_se_achica():
    frame = np.full((1080, 1920, 3), 90, dtype=np.uint8)
    img = leer(hacer_captura(frame, (500, 300, 700, 900), "salida"))
    assert img.shape[1] == ANCHO_MAXIMO
    assert img.shape[0] == 540   # mantiene la proporción


def test_no_toca_el_cuadro_original():
    frame = np.full((480, 640, 3), 90, dtype=np.uint8)
    hacer_captura(frame, (100, 100, 200, 300), "entrada")
    assert (frame == 90).all()


def test_dibuja_el_recuadro_de_la_persona():
    frame = np.full((480, 640, 3), 90, dtype=np.uint8)
    img = leer(hacer_captura(frame, (100, 100, 200, 300), "entrada"))
    # En el borde del recuadro el color ya no es el gris del fondo
    assert abs(int(img[200, 100, 1]) - 90) > 40

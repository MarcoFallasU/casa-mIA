"""Foto del momento de una entrada o salida, para mandarla a la API."""
import cv2
import numpy as np

ANCHO_MAXIMO = 960   # se achica para que pese poco (unos 100 KB); alcanza para ver quién era
CALIDAD_JPEG = 80

VERDE = (60, 200, 60)
ROJO = (60, 60, 230)
NEGRO = (0, 0, 0)


def hacer_captura(frame: np.ndarray, caja: tuple[float, float, float, float], tipo: str) -> bytes:
    """Devuelve la foto en JPEG, con un recuadro en la persona que entró o salió.

    No toca el cuadro original.
    """
    img = frame.copy()
    x1, y1, x2, y2 = (int(v) for v in caja)
    color = VERDE if tipo == "entrada" else ROJO
    cv2.rectangle(img, (x1, y1), (x2, y2), color, 3)
    texto = tipo.upper()
    pos = (x1, max(y1 - 10, 30))
    cv2.putText(img, texto, pos, cv2.FONT_HERSHEY_SIMPLEX, 1.0, NEGRO, 5, cv2.LINE_AA)
    cv2.putText(img, texto, pos, cv2.FONT_HERSHEY_SIMPLEX, 1.0, color, 2, cv2.LINE_AA)

    alto, ancho = img.shape[:2]
    if ancho > ANCHO_MAXIMO:
        escala = ANCHO_MAXIMO / ancho
        img = cv2.resize(img, (ANCHO_MAXIMO, round(alto * escala)), interpolation=cv2.INTER_AREA)

    ok, buffer = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, CALIDAD_JPEG])
    if not ok:
        raise RuntimeError("No se pudo convertir la captura a JPEG")
    return buffer.tobytes()

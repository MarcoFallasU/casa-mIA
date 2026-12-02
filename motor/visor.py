"""Ventana para ver cómo el motor mira la cámara.

Dibuja sobre el video: las zonas de la puerta, la línea (si se usa), las personas
que detecta (con su número de seguimiento) y los contadores.

Teclas: q o Esc = salir, espacio = pausar.
"""
import cv2
import numpy as np

from cruce import DetectorDeCruces
from zonas import Zona, zona_de

VERDE = (60, 200, 60)      # persona del lado de adentro
ROJO = (60, 60, 230)       # persona del lado de afuera
GRIS = (170, 170, 170)     # persona dentro de la zona de umbral (no se decide nada)
AMARILLO = (0, 220, 255)
BLANCO = (255, 255, 255)
NEGRO = (0, 0, 0)

# Color de cada zona por su nombre (BGR). Una zona con otro nombre sale gris.
COLORES_ZONA = {
    "rosa": (190, 80, 255),
    "verde": (60, 200, 60),
    "amarilla": (0, 220, 255),
}

CUADROS_DE_AVISO = 45  # cuántos cuadros se queda en pantalla el aviso de un evento


def _texto(img, texto, pos, color=BLANCO, escala=0.6, grosor=2):
    """Texto con borde negro para que se lea sobre cualquier fondo."""
    cv2.putText(img, texto, pos, cv2.FONT_HERSHEY_SIMPLEX, escala, NEGRO, grosor + 2, cv2.LINE_AA)
    cv2.putText(img, texto, pos, cv2.FONT_HERSHEY_SIMPLEX, escala, color, grosor, cv2.LINE_AA)


def _dibujar_zonas(img: np.ndarray, zonas: list[Zona]) -> np.ndarray:
    """Zonas como áreas de color semitransparentes."""
    capa = img.copy()
    for z in reversed(zonas):  # al revés: la primera del config queda arriba
        cv2.fillPoly(capa, [z.puntos.astype(np.int32)], COLORES_ZONA.get(z.nombre, GRIS))
    img = cv2.addWeighted(capa, 0.35, img, 0.65, 0)
    for z in zonas:
        cv2.polylines(img, [z.puntos.astype(np.int32)], True, COLORES_ZONA.get(z.nombre, GRIS), 2, cv2.LINE_AA)
    return img


def _dibujar_linea(img: np.ndarray, detector: DetectorDeCruces) -> np.ndarray:
    linea = detector.linea
    margen = detector.margen_px

    # Vector perpendicular a la línea, apuntando al lado positivo, de largo 1
    dx, dy = linea.x2 - linea.x1, linea.y2 - linea.y1
    largo = (dx * dx + dy * dy) ** 0.5
    nx, ny = -dy / largo, dx / largo

    # Zona de umbral: franja amarilla semitransparente alrededor de la línea
    franja = np.array(
        [
            (linea.x1 + nx * margen, linea.y1 + ny * margen),
            (linea.x2 + nx * margen, linea.y2 + ny * margen),
            (linea.x2 - nx * margen, linea.y2 - ny * margen),
            (linea.x1 - nx * margen, linea.y1 - ny * margen),
        ],
        dtype=np.int32,
    )
    capa = img.copy()
    cv2.fillPoly(capa, [franja], AMARILLO)
    img = cv2.addWeighted(capa, 0.25, img, 0.75, 0)

    cv2.line(img, (int(linea.x1), int(linea.y1)), (int(linea.x2), int(linea.y2)), AMARILLO, 2, cv2.LINE_AA)

    # Etiquetas de qué lado es adentro y cuál es afuera
    cx, cy = (linea.x1 + linea.x2) / 2, (linea.y1 + linea.y2) / 2
    signo_adentro = 1 if detector.adentro_es_positivo else -1
    for texto, signo, color in (("ADENTRO", signo_adentro, VERDE), ("AFUERA", -signo_adentro, ROJO)):
        pos = (int(cx + nx * signo * (margen + 25)) - 35, int(cy + ny * signo * (margen + 25)))
        _texto(img, texto, pos, color, escala=0.55)
    return img


def dibujar(
    frame: np.ndarray,
    detector: DetectorDeCruces | None,
    personas: list[tuple[int, float, float, float, float]],
    entradas: int,
    salidas: int,
    aviso: str | None = None,
    zonas: list[Zona] | None = None,
) -> np.ndarray:
    """Devuelve una copia del cuadro con todo dibujado.

    personas: lista de (id, x1, y1, x2, y2).
    detector: el de la línea, o None si no se usa.
    zonas: las zonas de la puerta, o None si no se usan.
    """
    img = frame.copy()

    if zonas:
        img = _dibujar_zonas(img, zonas)
    if detector:
        img = _dibujar_linea(img, detector)

    # Personas
    for id_persona, x1, y1, x2, y2 in personas:
        pie_x, pie_y = (x1 + x2) / 2, y2
        etiqueta = f"#{id_persona}"

        if zonas:
            nombre_zona = zona_de(zonas, pie_x, pie_y)
            color = COLORES_ZONA.get(nombre_zona, GRIS) if nombre_zona else BLANCO
        elif detector:
            d = detector.linea.distancia_con_signo(pie_x, pie_y)
            if abs(d) < detector.margen_px:
                color = GRIS
            elif (d > 0) == detector.adentro_es_positivo:
                color = VERDE
            else:
                color = ROJO
        else:
            color = BLANCO

        cv2.rectangle(img, (int(x1), int(y1)), (int(x2), int(y2)), color, 2)
        cv2.circle(img, (int(pie_x), int(pie_y)), 6, color, -1)
        _texto(img, etiqueta, (int(x1), max(int(y1) - 6, 14)), color, escala=0.6)

    # Contadores (arriba a la izquierda)
    dentro = max(0, entradas - salidas)
    _texto(img, f"Entradas: {entradas}   Salidas: {salidas}", (10, 25))
    _texto(img, f"Adentro (solo esta sesion): {dentro}", (10, 50))

    if aviso:
        _texto(img, aviso, (10, 85), AMARILLO, escala=0.9, grosor=2)

    return img


class Visor:
    """La ventana. Muestra cada cuadro y atiende las teclas."""

    def __init__(
        self,
        detector: DetectorDeCruces | None = None,
        zonas: list[Zona] | None = None,
        nombre: str = "casa-mIA (q para salir, espacio para pausar)",
    ):
        self.detector = detector
        self.zonas = zonas
        self.nombre = nombre
        self.entradas = 0
        self.salidas = 0
        self._aviso = None
        self._cuadros_aviso = 0
        self._primera_vez = True

    def registrar_evento(self, tipo: str, id_persona: int) -> None:
        if tipo == "entrada":
            self.entradas += 1
        else:
            self.salidas += 1
        self._aviso = f"{tipo.upper()}  persona #{id_persona}"
        self._cuadros_aviso = CUADROS_DE_AVISO

    def mostrar(self, frame: np.ndarray, personas: list) -> bool:
        """Muestra el cuadro. Devuelve False si el usuario quiere salir."""
        aviso = self._aviso if self._cuadros_aviso > 0 else None
        self._cuadros_aviso -= 1

        img = dibujar(frame, self.detector, personas, self.entradas, self.salidas, aviso, self.zonas)

        if self._primera_vez:
            cv2.namedWindow(self.nombre, cv2.WINDOW_NORMAL)
            alto, ancho = img.shape[:2]
            escala = min(1.0, 1100 / ancho, 700 / alto)  # que quepa en pantalla
            cv2.resizeWindow(self.nombre, int(ancho * escala), int(alto * escala))
            self._primera_vez = False

        cv2.imshow(self.nombre, img)
        tecla = cv2.waitKey(1) & 0xFF
        if tecla == ord(" "):  # pausa: espera otra tecla
            while True:
                tecla = cv2.waitKey(50) & 0xFF
                if tecla in (ord(" "), ord("q"), 27) or self._ventana_cerrada():
                    break
        if tecla in (ord("q"), 27) or self._ventana_cerrada():
            return False
        return True

    def _ventana_cerrada(self) -> bool:
        return cv2.getWindowProperty(self.nombre, cv2.WND_PROP_VISIBLE) < 1

    def cerrar(self) -> None:
        cv2.destroyAllWindows()

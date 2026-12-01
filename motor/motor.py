"""Motor de casa-mIA: mira el video, detecta personas, las sigue y cuenta
cuándo cruzan la línea de la puerta.

Uso:
    python motor.py                      # usa config.yaml y manda eventos a la API
    python motor.py --sin-api            # solo imprime los eventos (para pruebas con videos)
    python motor.py --ver --sin-api      # además abre una ventana para ver lo que "ve" el motor
    python motor.py --fuente 0 --ver     # usa la webcam de la PC en vez del video del config
    python motor.py --fuente ruta.mp4    # otro video, sin tocar el config
"""
import argparse
from pathlib import Path

import yaml

from cliente_api import enviar_evento
from cruce import DetectorDeCruces, Linea


def cargar_config(ruta: Path) -> dict:
    with open(ruta, encoding="utf-8") as f:
        return yaml.safe_load(f)


def resolver_fuente(fuente, carpeta_config: Path):
    """Webcam (número) y direcciones en vivo se dejan igual; los archivos se buscan desde la carpeta del config."""
    if isinstance(fuente, int):
        return fuente
    fuente = str(fuente)
    if fuente.isdigit():
        return int(fuente)
    if "://" in fuente:
        return fuente
    ruta = Path(fuente)
    return str(ruta if ruta.is_absolute() else (carpeta_config / ruta).resolve())


def fps_del_archivo(fuente) -> float | None:
    import cv2

    if not isinstance(fuente, str) or "://" in fuente:
        return None
    cap = cv2.VideoCapture(fuente)
    fps = cap.get(cv2.CAP_PROP_FPS)
    cap.release()
    return fps or None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--fuente", help="Video, dirección rtsp:// o número de webcam. Reemplaza lo del config")
    ap.add_argument("--sin-api", action="store_true", help="No mandar eventos a la API, solo imprimirlos")
    ap.add_argument("--ver", action="store_true", help="Abrir una ventana que muestra lo que ve el motor")
    args = ap.parse_args()

    ruta_config = Path(args.config).resolve()
    cfg = cargar_config(ruta_config)
    fuente = resolver_fuente(args.fuente if args.fuente is not None else cfg["fuente"], ruta_config.parent)
    fps = fps_del_archivo(fuente)

    # Se importa aquí porque tarda en cargar y las pruebas no lo necesitan
    from ultralytics import YOLO

    modelo = YOLO(cfg["modelo"])
    detector = None  # se crea con el primer cuadro, cuando se sabe el tamaño de la imagen
    visor = None

    print(f"Fuente: {fuente}")
    resultados = modelo.track(
        source=fuente,
        stream=True,
        persist=True,
        classes=[0],  # 0 = persona
        conf=cfg["confianza"],
        tracker="bytetrack.yaml",
        verbose=False,
    )

    try:
        for n_cuadro, r in enumerate(resultados):
            if detector is None:
                alto, ancho = r.orig_shape
                l = cfg["linea"]
                linea = Linea(l["x1"] * ancho, l["y1"] * alto, l["x2"] * ancho, l["y2"] * alto)
                detector = DetectorDeCruces(linea, cfg["adentro"], cfg["margen_px"])
                if args.ver:
                    from visor import Visor

                    visor = Visor(detector)

            personas = []
            if r.boxes.id is not None:
                for caja, id_persona in zip(r.boxes.xyxy.tolist(), r.boxes.id.int().tolist()):
                    x1, y1, x2, y2 = caja
                    personas.append((id_persona, x1, y1, x2, y2))
                    # Se usan los pies (centro de abajo de la caja): es donde la persona toca el piso
                    evento = detector.actualizar(id_persona, (x1 + x2) / 2, y2)
                    if evento is None:
                        continue

                    cuando = f"segundo {n_cuadro / fps:.1f}" if fps else f"cuadro {n_cuadro}"
                    print(f"[{evento}] persona {id_persona} ({cuando})")
                    if visor:
                        visor.registrar_evento(evento, id_persona)
                    if not args.sin_api:
                        enviar_evento(cfg["api_url"], evento)

            if visor and not visor.mostrar(r.orig_img, personas):
                break
    finally:
        if visor:
            visor.cerrar()


if __name__ == "__main__":
    main()

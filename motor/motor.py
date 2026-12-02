"""Motor de casa-mIA: mira el video, detecta personas, las sigue y cuenta entradas
y salidas.

Con `zonas` y `conteo` en el config cuenta según las zonas que toca cada persona
(ver conteo.py). Con `linea` en el config cuenta cuando una persona la cruza.

Uso:
    python motor.py                      # usa config.yaml y manda eventos a la API
    python motor.py --sin-api            # solo imprime los eventos (para pruebas con videos)
    python motor.py --ver --sin-api      # además abre una ventana para ver lo que "ve" el motor
    python motor.py --fuente 0 --ver     # usa la webcam de la PC en vez del video del config
    python motor.py --fuente ruta.mp4    # otro video, sin tocar el config
"""
import argparse
import time
from pathlib import Path

import yaml

from captura import hacer_captura
from cliente_api import EnviadorEventos, Latidos
from conteo import ContadorPorZonas
from cruce import DetectorDeCruces, Linea
from entorno import ajustes_de_la_api, cargar_env
from zonas import crear_zonas, zonas_que_toca

# El .env de la raíz del proyecto: dirección de la API en la nube y la clave del motor
cargar_env(Path(__file__).resolve().parent.parent / ".env")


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
    iniciado = False   # las zonas y la línea se crean con el primer cuadro, cuando se sabe el tamaño de la imagen
    detector = None    # el de la línea (solo si el config tiene "linea")
    zonas = None       # las zonas (solo si el config tiene "zonas")
    conteo = None      # el conteo por zonas (solo si el config tiene "conteo")
    visor = None

    latidos = None
    enviador = None
    mandar_capturas = cfg.get("enviar_capturas", True)
    if not args.sin_api:
        api_url, clave = ajustes_de_la_api(cfg["api_url"])
        print(f"API: {api_url} ({'con' if clave else 'sin'} clave del motor)")
        latidos = Latidos(api_url, clave)  # le avisa a la API que el motor sigue viendo video
        latidos.iniciar()
        enviador = EnviadorEventos(api_url, clave)  # manda entradas y salidas sin frenar el video
        enviador.iniciar()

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
            if not iniciado:
                alto, ancho = r.orig_shape
                if cfg.get("linea"):
                    l = cfg["linea"]
                    linea = Linea(l["x1"] * ancho, l["y1"] * alto, l["x2"] * ancho, l["y2"] * alto)
                    detector = DetectorDeCruces(linea, cfg["adentro"], cfg["margen_px"])
                if cfg.get("zonas"):
                    zonas = crear_zonas(cfg["zonas"], ancho, alto)
                if cfg.get("conteo"):
                    if not zonas:
                        raise SystemExit("El config tiene 'conteo' pero no tiene 'zonas'.")
                    c = cfg["conteo"]
                    conteo = ContadorPorZonas(
                        c["afuera"], c["adentro"], c.get("confirmar_s", 0.0), c.get("espera_s", 0.0)
                    )
                if detector and conteo:
                    raise SystemExit("El config tiene 'linea' y 'conteo' a la vez. Usa solo uno, o se cuenta doble.")
                if not detector and not conteo:
                    raise SystemExit("El config no tiene ni 'linea' ni 'conteo'. Agrega alguno de los dos.")
                if args.ver:
                    from visor import Visor

                    visor = Visor(detector, zonas)
                iniciado = True

            if latidos:
                latidos.cuadro_procesado()

            cuando = f"segundo {n_cuadro / fps:.1f}" if fps else f"cuadro {n_cuadro}"
            # El tiempo del video: en un archivo se calcula por el cuadro, en vivo es el reloj
            ahora = n_cuadro / fps if fps else time.monotonic()
            personas = []
            if r.boxes.id is not None:
                for caja, id_persona in zip(r.boxes.xyxy.tolist(), r.boxes.id.int().tolist()):
                    x1, y1, x2, y2 = caja
                    personas.append((id_persona, x1, y1, x2, y2))
                    # Se usan los pies (centro de abajo de la caja): es donde la persona toca el piso
                    pie_x, pie_y = (x1 + x2) / 2, y2

                    evento = None
                    if detector:
                        evento = detector.actualizar(id_persona, pie_x, pie_y)
                    elif conteo:
                        estaba_en_proceso = conteo.en_proceso(id_persona)
                        evento = conteo.actualizar(id_persona, zonas_que_toca(zonas, pie_x, pie_y), ahora)
                        if not estaba_en_proceso and conteo.en_proceso(id_persona):
                            print(f"[en proceso] persona {id_persona}, empezó en {conteo.primera_zona(id_persona)} ({cuando})")

                    if evento is None:
                        continue
                    print(f"[{evento}] persona {id_persona} ({cuando})")
                    if visor:
                        visor.registrar_evento(evento, id_persona)
                    if enviador:
                        foto = None
                        if mandar_capturas:
                            try:
                                foto = hacer_captura(r.orig_img, caja, evento)
                            except Exception as e:  # noqa: BLE001 - sin foto, pero el evento se manda igual
                                print(f"[aviso] No se pudo hacer la captura: {e}")
                        enviador.enviar(evento, foto)

            if visor and not visor.mostrar(r.orig_img, personas):
                break
    finally:
        if enviador:
            enviador.detener()  # termina de mandar lo que quedó en la fila
        if latidos:
            latidos.detener()
        if visor:
            visor.cerrar()


if __name__ == "__main__":
    main()

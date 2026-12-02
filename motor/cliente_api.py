"""Habla con la API. Si la API no responde, avisa y sigue (el motor no se cae)."""
import threading
import time
from datetime import datetime

import requests


def enviar_evento(api_url: str, tipo: str, cantidad: int = 1, origen: str = "camara") -> bool:
    cuerpo = {
        "tipo": tipo,
        "cantidad": cantidad,
        "origen": origen,
        "hora": datetime.now().astimezone().isoformat(),
    }
    try:
        r = requests.post(f"{api_url}/eventos", json=cuerpo, timeout=3)
        r.raise_for_status()
        return True
    except requests.RequestException as e:
        print(f"[aviso] No se pudo mandar el evento a la API: {e}")
        return False


class Latidos:
    """Le avisa a la API cada tanto que el motor sigue vivo.

    La señal solo se manda si el motor está recibiendo cuadros de video. Si el
    video se corta, la señal se calla y la API marca el conteo como incierto.
    """

    def __init__(self, api_url: str, cada_s: float = 10, max_sin_cuadros_s: float = 15, post=requests.post):
        self.api_url = api_url
        self.cada_s = cada_s
        self.max_sin_cuadros_s = max_sin_cuadros_s
        self._post = post
        self._ultimo_cuadro: float | None = None
        self._fallo_avisado = False
        self._parar = threading.Event()
        self._hilo: threading.Thread | None = None

    def cuadro_procesado(self) -> None:
        """El motor llama esto con cada cuadro de video que procesa."""
        self._ultimo_cuadro = time.monotonic()

    def _mandar_si_hay_video(self) -> bool:
        if self._ultimo_cuadro is None or time.monotonic() - self._ultimo_cuadro > self.max_sin_cuadros_s:
            return False
        try:
            r = self._post(f"{self.api_url}/latido", json={"componente": "motor"}, timeout=3)
            r.raise_for_status()
            self._fallo_avisado = False
            return True
        except requests.RequestException as e:
            if not self._fallo_avisado:  # avisar una vez, no cada 10 segundos
                print(f"[aviso] No se pudo mandar la señal de vida a la API: {e}")
                self._fallo_avisado = True
            return False

    def iniciar(self) -> None:
        def bucle():
            while True:
                self._mandar_si_hay_video()
                if self._parar.wait(self.cada_s):
                    return

        self._hilo = threading.Thread(target=bucle, daemon=True)
        self._hilo.start()

    def detener(self) -> None:
        self._parar.set()

"""Habla con la API. Si la API no responde, avisa y sigue (el motor no se cae)."""
import queue
import threading
import time
from datetime import datetime

import requests


class EnviadorEventos:
    """Manda a la API cada entrada o salida, con su captura, en segundo plano.

    El motor solo deja el evento en una fila y sigue mirando el video; un hilo
    aparte lo manda. Así una API lenta o caída no frena el conteo.

    Si la API no se alcanza (sin conexión), reintenta unas veces. Si la API
    tarda en contestar, no reintenta: puede que sí lo haya recibido, y
    reintentar contaría a la persona dos veces.
    """

    # La API gratuita de Render se duerme si nadie la usa y tarda cerca de un minuto
    # en despertar. Se le da ese tiempo antes de dar el envío por perdido.
    ESPERA_RESPUESTA_S = 70

    def __init__(
        self,
        api_url: str,
        clave: str | None = None,
        origen: str = "camara",
        intentos: int = 3,
        espera_entre_intentos_s: float = 2,
        post=requests.post,
        put=requests.put,
        dormir=time.sleep,
    ):
        self.api_url = api_url
        self._encabezados = {"X-Clave-Motor": clave} if clave else {}
        self.origen = origen
        self.intentos = intentos
        self.espera_s = espera_entre_intentos_s
        self._post = post
        self._put = put
        self._dormir = dormir
        self._fila: queue.Queue = queue.Queue()
        self._hilo: threading.Thread | None = None

    def enviar(self, tipo: str, captura: bytes | None = None, cantidad: int = 1) -> None:
        """Deja el evento en la fila. La hora es la de ahora, aunque se mande después."""
        hora = datetime.now().astimezone().isoformat()
        self._fila.put((tipo, cantidad, hora, captura))

    def _con_reintentos(self, que: str, hacer):
        for intento in range(1, self.intentos + 1):
            try:
                r = hacer()
                r.raise_for_status()
                return r
            except requests.ConnectionError as e:
                if intento == self.intentos:
                    print(f"[aviso] No se pudo mandar {que} a la API tras {self.intentos} intentos: {e}")
                    return None
                self._dormir(self.espera_s)
            except requests.RequestException as e:
                respuesta = getattr(e, "response", None)
                if respuesta is not None and respuesta.status_code == 401:
                    print(f"[aviso] La API rechazó {que}: falta CASA_CLAVE_MOTOR en el .env o es incorrecta")
                else:
                    print(f"[aviso] No se pudo mandar {que} a la API: {e}")
                return None
        return None

    def procesar(self, item) -> bool:
        """Manda un evento y, si hay, su captura. Devuelve True si el evento llegó."""
        tipo, cantidad, hora, captura = item
        cuerpo = {"tipo": tipo, "cantidad": cantidad, "origen": self.origen, "hora": hora}
        r = self._con_reintentos(
            "el evento",
            lambda: self._post(
                f"{self.api_url}/eventos", json=cuerpo, headers=self._encabezados, timeout=self.ESPERA_RESPUESTA_S
            ),
        )
        if r is None:
            return False

        evento_id = r.json().get("id")
        if captura and evento_id is not None:
            self._con_reintentos(
                "la captura",
                lambda: self._put(
                    f"{self.api_url}/eventos/{evento_id}/captura",
                    data=captura,
                    headers={**self._encabezados, "Content-Type": "image/jpeg"},
                    timeout=self.ESPERA_RESPUESTA_S,
                ),
            )
        return True

    def iniciar(self) -> None:
        def bucle():
            while True:
                item = self._fila.get()
                if item is None:
                    return
                try:
                    self.procesar(item)
                except Exception as e:  # noqa: BLE001 - el hilo nunca debe morir
                    print(f"[aviso] Error inesperado al mandar un evento: {e}")

        self._hilo = threading.Thread(target=bucle, daemon=True)
        self._hilo.start()

    def detener(self, esperar_s: float = 10) -> None:
        """Termina de mandar lo que quedó en la fila (hasta `esperar_s` segundos) y se detiene."""
        self._fila.put(None)
        if self._hilo:
            self._hilo.join(timeout=esperar_s)


class Latidos:
    """Le avisa a la API cada tanto que el motor sigue vivo.

    La señal solo se manda si el motor está recibiendo cuadros de video. Si el
    video se corta, la señal se calla y la API marca el conteo como incierto.
    """

    def __init__(
        self,
        api_url: str,
        clave: str | None = None,
        cada_s: float = 10,
        max_sin_cuadros_s: float = 15,
        post=requests.post,
    ):
        self.api_url = api_url
        self._encabezados = {"X-Clave-Motor": clave} if clave else {}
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
            r = self._post(
                f"{self.api_url}/latido", json={"componente": "motor"}, headers=self._encabezados, timeout=30
            )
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

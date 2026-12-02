"""Señal de vida del motor y cortes.

El motor manda una señal cada 10 segundos mientras está procesando video.
Si la señal deja de llegar (corte de luz, internet con una cámara en la nube,
motor caído, API caída), el conteo puede haberse desfasado:

- Se guarda un "corte" en el historial con su hora de inicio.
- El estado pasa a "incierto".
- Cuando la señal vuelve, se guarda la hora de fin del corte. El estado sigue
  incierto hasta que alguien corrige el número a mano.

La señal se lleva en la memoria de la API, no en la base de datos: escribir
cada 10 segundos tendría despierta todo el día la base de la nube (Neon), que
en el plan gratuito tiene un límite de horas. A la base solo se va cuando
empieza o termina un corte, y para guardar la última señal cada cierto tiempo
(así, si la API se reinicia, sabe desde cuándo no había señal).
"""
import threading
from datetime import datetime


def _hora_corta(momento: datetime) -> str:
    return momento.astimezone().strftime("%H:%M")


def _corte_abierto(con) -> dict | None:
    return con.uno("SELECT id, hora FROM eventos WHERE tipo = 'corte' AND fin IS NULL")


def _guardar_latido(con, componente: str, momento: datetime) -> None:
    con.ejecutar(
        "INSERT INTO latidos (componente, ultima_vez) VALUES (:c, :t) "
        "ON CONFLICT (componente) DO UPDATE SET ultima_vez = excluded.ultima_vez",
        c=componente,
        t=momento.isoformat(),
    )


class Vigilante:
    def __init__(self, max_sin_senal_s: float = 60, guardar_cada_s: float = 1800):
        self.max_sin_senal_s = max_sin_senal_s
        self.guardar_cada_s = guardar_cada_s
        self.ultimo_latido: datetime | None = None
        self.corte_abierto = False
        self._ultimo_guardado: datetime | None = None
        self._candado = threading.Lock()  # el vigilante y las peticiones corren en hilos distintos

    def cargar(self, conectar) -> None:
        """Al arrancar la API: recupera la última señal guardada y si había un corte abierto."""
        with self._candado, conectar() as con:
            fila = con.uno("SELECT ultima_vez FROM latidos WHERE componente = 'motor'")
            self.ultimo_latido = datetime.fromisoformat(fila["ultima_vez"]) if fila else None
            self._ultimo_guardado = self.ultimo_latido
            self.corte_abierto = _corte_abierto(con) is not None

    def registrar(self, conectar, ahora: datetime) -> None:
        """Llegó una señal del motor."""
        with self._candado:
            self.ultimo_latido = ahora
            cerrar_corte = self.corte_abierto
            toca_guardar = (
                self._ultimo_guardado is None
                or (ahora - self._ultimo_guardado).total_seconds() >= self.guardar_cada_s
            )
            if not (cerrar_corte or toca_guardar):
                return  # lo normal: no se toca la base de datos
            with conectar() as con:
                if cerrar_corte:
                    corte = _corte_abierto(con)
                    if corte:
                        con.ejecutar("UPDATE eventos SET fin = :fin WHERE id = :id", fin=ahora.isoformat(), id=corte["id"])
                        inicio = datetime.fromisoformat(corte["hora"])
                        con.ejecutar(
                            "UPDATE estado SET confiable = 0, motivo_incierto = :m WHERE id = 1",
                            m=f"hubo un corte de {_hora_corta(inicio)} a {_hora_corta(ahora)}; el conteo puede estar mal",
                        )
                    self.corte_abierto = False
                _guardar_latido(con, "motor", ahora)
                self._ultimo_guardado = ahora

    def revisar(self, conectar, ahora: datetime) -> bool:
        """Mira si el motor lleva demasiado sin dar señal. Devuelve True si hay un corte en curso."""
        with self._candado:
            if self.ultimo_latido is None:
                return False  # el motor nunca ha dado señal: todavía no hay nada que vigilar
            if (ahora - self.ultimo_latido).total_seconds() <= self.max_sin_senal_s:
                return False
            if not self.corte_abierto:
                with conectar() as con:
                    if not _corte_abierto(con):
                        con.ejecutar(
                            "INSERT INTO eventos (tipo, cantidad, origen, hora, nota) "
                            "VALUES ('corte', 0, 'sistema', :hora, 'sin señal del motor')",
                            hora=self.ultimo_latido.isoformat(),
                        )
                    con.ejecutar(
                        "UPDATE estado SET confiable = 0, motivo_incierto = :m WHERE id = 1",
                        m=f"sin señal del motor desde las {_hora_corta(self.ultimo_latido)}",
                    )
                self.corte_abierto = True
            return True

    def guardar(self, conectar) -> None:
        """Al apagarse la API: deja guardada la última señal para la próxima vez."""
        with self._candado:
            if self.ultimo_latido and self.ultimo_latido != self._ultimo_guardado:
                with conectar() as con:
                    _guardar_latido(con, "motor", self.ultimo_latido)
                self._ultimo_guardado = self.ultimo_latido

    def estado_del_motor(self, ahora: datetime) -> dict:
        if self.ultimo_latido is None:
            return {"estado": "sin datos", "ultimo_latido": None, "segundos_sin_senal": None}
        segundos = round((ahora - self.ultimo_latido).total_seconds(), 1)
        return {
            "estado": "ok" if segundos <= self.max_sin_senal_s else "sin señal",
            "ultimo_latido": self.ultimo_latido.isoformat(),
            "segundos_sin_senal": segundos,
        }

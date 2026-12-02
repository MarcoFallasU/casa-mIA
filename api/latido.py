"""Señal de vida del motor y cortes.

El motor manda una señal cada pocos segundos mientras está procesando video.
Si la señal deja de llegar (corte de luz, internet con una cámara en la nube,
motor caído, API caída), el conteo puede haberse desfasado:

- Se guarda un "corte" en el historial con su hora de inicio.
- El estado pasa a "incierto".
- Cuando la señal vuelve, se guarda la hora de fin del corte. El estado sigue
  incierto hasta que alguien corrige el número a mano.
"""
from datetime import datetime
from typing import Optional


def _hora_corta(iso: str) -> str:
    return datetime.fromisoformat(iso).astimezone().strftime("%H:%M")


def _corte_abierto(con):
    return con.execute("SELECT id, hora FROM eventos WHERE tipo = 'corte' AND fin IS NULL").fetchone()


def registrar_latido(con, componente: str, ahora: datetime) -> None:
    con.execute(
        "INSERT INTO latidos (componente, ultima_vez) VALUES (?, ?) "
        "ON CONFLICT(componente) DO UPDATE SET ultima_vez = excluded.ultima_vez",
        (componente, ahora.isoformat()),
    )
    corte = _corte_abierto(con)
    if corte:
        con.execute("UPDATE eventos SET fin = ? WHERE id = ?", (ahora.isoformat(), corte["id"]))
        con.execute(
            "UPDATE estado SET confiable = 0, motivo_incierto = ? WHERE id = 1",
            (f"hubo un corte de {_hora_corta(corte['hora'])} a {_hora_corta(ahora.isoformat())}; el conteo puede estar mal",),
        )


def revisar(con, ahora: datetime, max_sin_senal_s: float) -> bool:
    """Mira si el motor lleva demasiado sin dar señal. Devuelve True si hay un corte en curso."""
    fila = con.execute("SELECT ultima_vez FROM latidos WHERE componente = 'motor'").fetchone()
    if not fila:
        return False  # el motor nunca ha dado señal: todavía no hay nada que vigilar

    ultima = datetime.fromisoformat(fila["ultima_vez"])
    if (ahora - ultima).total_seconds() <= max_sin_senal_s:
        return False

    if not _corte_abierto(con):
        con.execute(
            "INSERT INTO eventos (tipo, cantidad, origen, hora, nota) VALUES ('corte', 0, 'sistema', ?, ?)",
            (ultima.isoformat(), "sin señal del motor"),
        )
    # Mientras dure el corte no puede ser confiable, ni siquiera si alguien corrigió el número
    con.execute(
        "UPDATE estado SET confiable = 0, motivo_incierto = ? WHERE id = 1",
        (f"sin señal del motor desde las {_hora_corta(ultima.isoformat())}",),
    )
    return True


def estado_del_motor(con, ahora: datetime, max_sin_senal_s: float) -> dict:
    fila = con.execute("SELECT ultima_vez FROM latidos WHERE componente = 'motor'").fetchone()
    if not fila:
        return {"estado": "sin datos", "ultimo_latido": None, "segundos_sin_senal": None}
    ultima = datetime.fromisoformat(fila["ultima_vez"])
    segundos: Optional[float] = round((ahora - ultima).total_seconds(), 1)
    return {
        "estado": "ok" if segundos <= max_sin_senal_s else "sin señal",
        "ultimo_latido": fila["ultima_vez"],
        "segundos_sin_senal": segundos,
    }

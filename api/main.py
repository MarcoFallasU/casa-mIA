"""API de casa-mIA: guarda el conteo de personas y el historial.

No sabe nada de video ni de IA. Recibe eventos (entró alguien, salió alguien)
y responde cuántas personas hay.
"""
import asyncio
import os
import shutil
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import db
import latido


def _max_sin_senal_s() -> float:
    """Cuántos segundos sin señal del motor se aguantan antes de marcar un corte."""
    return float(os.environ.get("CASA_LATIDO_MAX_S", "60"))


def _revisar_latido() -> None:
    with db.conectar() as con:
        latido.revisar(con, _ahora(), _max_sin_senal_s())


async def _vigilar(cada_s: float) -> None:
    """Revisa cada tanto si el motor sigue dando señal."""
    while True:
        await asyncio.sleep(cada_s)
        await asyncio.to_thread(_revisar_latido)


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    db.iniciar()
    cada_s = float(os.environ.get("CASA_VIGILANTE_S", "5"))  # 0 = sin vigilante (para las pruebas)
    tarea = asyncio.create_task(_vigilar(cada_s)) if cada_s > 0 else None
    yield
    if tarea:
        tarea.cancel()


app = FastAPI(title="casa-mIA", lifespan=ciclo_de_vida)


class EventoEntrada(BaseModel):
    tipo: Literal["entrada", "salida"]
    cantidad: int = Field(1, ge=1)
    origen: Literal["camara", "manual", "simulador"]
    hora: Optional[datetime] = None


class Correccion(BaseModel):
    personas: int = Field(..., ge=0)


class Latido(BaseModel):
    componente: Literal["motor"] = "motor"


def _ahora() -> datetime:
    return datetime.now().astimezone()


def _leer_estado(con) -> dict:
    fila = con.execute("SELECT * FROM estado WHERE id = 1").fetchone()
    return {
        "personas": fila["personas"],
        "hay_alguien": fila["personas"] > 0,
        "confiable": bool(fila["confiable"]),
        "ultimo_movimiento": fila["ultimo_movimiento"],
        "motivo_incierto": fila["motivo_incierto"],
    }


@app.post("/eventos", status_code=201)
def registrar_evento(evento: EventoEntrada):
    hora = (evento.hora or _ahora()).isoformat()
    with db.conectar() as con:
        estado = con.execute("SELECT * FROM estado WHERE id = 1").fetchone()
        personas = estado["personas"]
        confiable = estado["confiable"]
        motivo = estado["motivo_incierto"]
        anomalia = 0
        nota = None

        if evento.tipo == "entrada":
            personas += evento.cantidad
        else:
            if evento.cantidad > personas:
                # El conteo nunca baja de 0. Se guarda como anomalía y el
                # estado pasa a incierto porque seguramente se perdió una entrada.
                anomalia = 1
                nota = f"salieron {evento.cantidad} pero había {personas}"
                confiable = 0
                motivo = "salida con menos personas de las que había"
                personas = 0
            else:
                personas -= evento.cantidad

        con.execute(
            "INSERT INTO eventos (tipo, cantidad, origen, hora, anomalia, nota) VALUES (?, ?, ?, ?, ?, ?)",
            (evento.tipo, evento.cantidad, evento.origen, hora, anomalia, nota),
        )
        con.execute(
            "UPDATE estado SET personas = ?, confiable = ?, motivo_incierto = ?, ultimo_movimiento = ? WHERE id = 1",
            (personas, confiable, motivo, hora),
        )
        return {"anomalia": bool(anomalia), **_leer_estado(con)}


@app.get("/estado")
def estado():
    with db.conectar() as con:
        return _leer_estado(con)


@app.post("/estado/corregir")
def corregir(correccion: Correccion):
    hora = _ahora().isoformat()
    with db.conectar() as con:
        con.execute(
            "INSERT INTO eventos (tipo, cantidad, origen, hora) VALUES ('correccion', ?, 'manual', ?)",
            (correccion.personas, hora),
        )
        con.execute(
            "UPDATE estado SET personas = ?, confiable = 1, motivo_incierto = NULL WHERE id = 1",
            (correccion.personas,),
        )
        return _leer_estado(con)


@app.get("/eventos")
def historial(limite: int = 50):
    limite = max(1, min(limite, 500))
    with db.conectar() as con:
        filas = con.execute(
            "SELECT id, tipo, cantidad, origen, hora, anomalia, nota, fin FROM eventos ORDER BY id DESC LIMIT ?",
            (limite,),
        ).fetchall()
    return [{**dict(f), "anomalia": bool(f["anomalia"])} for f in filas]


@app.post("/latido")
def recibir_latido(l: Latido):
    """El motor avisa que sigue vivo y procesando video."""
    with db.conectar() as con:
        latido.registrar_latido(con, l.componente, _ahora())
    return {"ok": True}


@app.get("/salud")
def salud():
    try:
        with db.conectar() as con:
            con.execute("SELECT 1")
            motor = latido.estado_del_motor(con, _ahora(), _max_sin_senal_s())
        base = "ok"
    except Exception as e:  # noqa: BLE001
        base = f"error: {e}"
        motor = None
    uso = shutil.disk_usage(".")
    return {
        "api": "ok",
        "base_de_datos": base,
        "motor": motor,  # si el motor está viendo video; la cámara cuenta como parte del motor
        "disco_usado_pct": round(uso.used / uso.total * 100, 1),
    }


# La página web para la familia (carpeta frontend/). Va al final para que las rutas
# de arriba (/estado, /eventos, ...) tengan prioridad sobre ella.
CARPETA_WEB = Path(__file__).parent.parent / "frontend"
if (CARPETA_WEB / "index.html").exists():
    app.mount("/", StaticFiles(directory=CARPETA_WEB, html=True), name="web")

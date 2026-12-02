"""API de casa-mIA: guarda el conteo de personas y el historial.

No sabe nada de video ni de IA. Recibe eventos (entró alguien, salió alguien)
y responde cuántas personas hay.
"""
import asyncio
import os
import shutil
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Request, Response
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

        cursor = con.execute(
            "INSERT INTO eventos (tipo, cantidad, origen, hora, anomalia, nota) VALUES (?, ?, ?, ?, ?, ?)",
            (evento.tipo, evento.cantidad, evento.origen, hora, anomalia, nota),
        )
        con.execute(
            "UPDATE estado SET personas = ?, confiable = ?, motivo_incierto = ?, ultimo_movimiento = ? WHERE id = 1",
            (personas, confiable, motivo, hora),
        )
        # "id" sirve para mandar después la captura de este evento
        return {"id": cursor.lastrowid, "anomalia": bool(anomalia), **_leer_estado(con)}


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
            "SELECT e.id, e.tipo, e.cantidad, e.origen, e.hora, e.anomalia, e.nota, e.fin, "
            "c.evento_id IS NOT NULL AS tiene_captura "
            "FROM eventos e LEFT JOIN capturas c ON c.evento_id = e.id "
            "ORDER BY e.id DESC LIMIT ?",
            (limite,),
        ).fetchall()
    return [{**dict(f), "anomalia": bool(f["anomalia"]), "tiene_captura": bool(f["tiene_captura"])} for f in filas]


# --- Capturas ---------------------------------------------------------------

MAX_CAPTURA_BYTES = 2 * 1024 * 1024  # 2 MB: una foto del motor pesa mucho menos


def _dias_de_capturas() -> float:
    """Cuántos días se guardan las capturas antes de borrarse solas."""
    return float(os.environ.get("CASA_CAPTURAS_DIAS", "30"))


def _borrar_capturas_viejas(con, ahora: datetime, dias: float) -> int:
    limite = (ahora - timedelta(days=dias)).isoformat()
    return con.execute("DELETE FROM capturas WHERE creada < ?", (limite,)).rowcount


@app.put("/eventos/{evento_id}/captura", status_code=201)
async def subir_captura(evento_id: int, request: Request):
    """El motor manda la foto (JPEG) del momento de una entrada o salida.

    El cuerpo es la imagen tal cual, con Content-Type: image/jpeg.
    """
    largo = request.headers.get("content-length")
    if largo and largo.isdigit() and int(largo) > MAX_CAPTURA_BYTES:
        raise HTTPException(413, "La captura es demasiado grande")
    datos = await request.body()
    if len(datos) > MAX_CAPTURA_BYTES:
        raise HTTPException(413, "La captura es demasiado grande")
    if not datos.startswith(b"\xff\xd8"):
        raise HTTPException(415, "La captura tiene que ser una imagen JPEG")

    ahora = _ahora()
    with db.conectar() as con:
        if not con.execute("SELECT 1 FROM eventos WHERE id = ?", (evento_id,)).fetchone():
            raise HTTPException(404, "No existe ese evento")
        con.execute(
            "INSERT INTO capturas (evento_id, jpg, creada) VALUES (?, ?, ?) "
            "ON CONFLICT(evento_id) DO UPDATE SET jpg = excluded.jpg, creada = excluded.creada",
            (evento_id, datos, ahora.isoformat()),
        )
        _borrar_capturas_viejas(con, ahora, _dias_de_capturas())
    return {"ok": True, "evento_id": evento_id, "bytes": len(datos)}


@app.get("/eventos/{evento_id}/captura")
def ver_captura(evento_id: int):
    with db.conectar() as con:
        fila = con.execute("SELECT jpg FROM capturas WHERE evento_id = ?", (evento_id,)).fetchone()
    if not fila:
        raise HTTPException(404, "Ese evento no tiene captura")
    return Response(content=fila["jpg"], media_type="image/jpeg")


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

"""API de casa-mIA: guarda el conteo de personas y el historial.

No sabe nada de video ni de IA. Recibe eventos (entró alguien, salió alguien)
y responde cuántas personas hay.

Funciona igual en tu computadora (SQLite, sin claves) y en la nube (Render +
Postgres de Neon, con claves). Ver db.py y seguridad.py.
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
import seguridad
from latido import Vigilante

# Lleva la señal de vida del motor. Se crea al arrancar la API.
vigilante = Vigilante()


def _ahora() -> datetime:
    return datetime.now().astimezone()


def _revisar_latido() -> None:
    vigilante.revisar(db.conectar, _ahora())


async def _vigilar(cada_s: float) -> None:
    """Revisa cada tanto si el motor sigue dando señal."""
    while True:
        await asyncio.sleep(cada_s)
        try:
            await asyncio.to_thread(_revisar_latido)
        except Exception as e:  # noqa: BLE001 - un error de la base no debe apagar al vigilante
            print(f"[aviso] El vigilante no pudo revisar la señal del motor: {e}")


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    global vigilante
    seguridad.revisar_configuracion()
    db.iniciar()
    vigilante = Vigilante(
        max_sin_senal_s=float(os.environ.get("CASA_LATIDO_MAX_S", "60")),
        guardar_cada_s=float(os.environ.get("CASA_LATIDO_GUARDAR_S", "1800")),
    )
    vigilante.cargar(db.conectar)
    cada_s = float(os.environ.get("CASA_VIGILANTE_S", "5"))  # 0 = sin vigilante de fondo (para las pruebas)
    tarea = asyncio.create_task(_vigilar(cada_s)) if cada_s > 0 else None
    yield
    if tarea:
        tarea.cancel()
    vigilante.guardar(db.conectar)


app = FastAPI(title="casa-mIA", lifespan=ciclo_de_vida)
app.middleware("http")(seguridad.proteger)


class EventoEntrada(BaseModel):
    tipo: Literal["entrada", "salida"]
    cantidad: int = Field(1, ge=1)
    origen: Literal["camara", "manual", "simulador"]
    hora: Optional[datetime] = None


class Correccion(BaseModel):
    personas: int = Field(..., ge=0)


class Latido(BaseModel):
    componente: Literal["motor"] = "motor"


def _leer_estado(con) -> dict:
    fila = con.uno("SELECT * FROM estado WHERE id = 1")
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
        estado = con.uno("SELECT * FROM estado WHERE id = 1")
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

        nuevo = con.uno(
            "INSERT INTO eventos (tipo, cantidad, origen, hora, anomalia, nota) "
            "VALUES (:tipo, :cantidad, :origen, :hora, :anomalia, :nota) RETURNING id",
            tipo=evento.tipo, cantidad=evento.cantidad, origen=evento.origen, hora=hora, anomalia=anomalia, nota=nota,
        )
        con.ejecutar(
            "UPDATE estado SET personas = :p, confiable = :c, motivo_incierto = :m, ultimo_movimiento = :u WHERE id = 1",
            p=personas, c=confiable, m=motivo, u=hora,
        )
        # "id" sirve para mandar después la captura de este evento
        return {"id": nuevo["id"], "anomalia": bool(anomalia), **_leer_estado(con)}


@app.get("/estado")
def estado():
    # Se revisa la señal del motor también aquí: en la nube la API puede haber
    # estado dormida y el vigilante de fondo todavía no alcanzó a revisar.
    vigilante.revisar(db.conectar, _ahora())
    with db.conectar() as con:
        return _leer_estado(con)


@app.post("/estado/corregir")
def corregir(correccion: Correccion):
    hora = _ahora().isoformat()
    with db.conectar() as con:
        con.ejecutar(
            "INSERT INTO eventos (tipo, cantidad, origen, hora) VALUES ('correccion', :p, 'manual', :h)",
            p=correccion.personas, h=hora,
        )
        if vigilante.corte_abierto:
            # El motor sigue sin dar señal: el número nuevo se guarda, pero no puede ser confiable
            con.ejecutar("UPDATE estado SET personas = :p WHERE id = 1", p=correccion.personas)
        else:
            con.ejecutar(
                "UPDATE estado SET personas = :p, confiable = 1, motivo_incierto = NULL WHERE id = 1",
                p=correccion.personas,
            )
        return _leer_estado(con)


@app.get("/eventos")
def historial(limite: int = 50):
    limite = max(1, min(limite, 500))
    with db.conectar() as con:
        filas = con.todos(
            "SELECT e.id, e.tipo, e.cantidad, e.origen, e.hora, e.anomalia, e.nota, e.fin, "
            "c.evento_id IS NOT NULL AS tiene_captura "
            "FROM eventos e LEFT JOIN capturas c ON c.evento_id = e.id "
            "ORDER BY e.id DESC LIMIT :limite",
            limite=limite,
        )
    return [{**f, "anomalia": bool(f["anomalia"]), "tiene_captura": bool(f["tiene_captura"])} for f in filas]


# --- Capturas ---------------------------------------------------------------

MAX_CAPTURA_BYTES = 2 * 1024 * 1024  # 2 MB: una foto del motor pesa mucho menos


def _dias_de_capturas() -> float:
    """Cuántos días se guardan las capturas antes de borrarse solas."""
    return float(os.environ.get("CASA_CAPTURAS_DIAS", "30"))


def _borrar_capturas_viejas(con, ahora: datetime, dias: float) -> int:
    limite = (ahora - timedelta(days=dias)).isoformat()
    return con.ejecutar("DELETE FROM capturas WHERE creada < :limite", limite=limite)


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

    def guardar():
        with db.conectar() as con:
            if not con.uno("SELECT 1 AS hay FROM eventos WHERE id = :id", id=evento_id):
                return False
            con.ejecutar(
                "INSERT INTO capturas (evento_id, jpg, creada) VALUES (:id, :jpg, :creada) "
                "ON CONFLICT (evento_id) DO UPDATE SET jpg = excluded.jpg, creada = excluded.creada",
                id=evento_id, jpg=datos, creada=ahora.isoformat(),
            )
            _borrar_capturas_viejas(con, ahora, _dias_de_capturas())
            return True

    # La base de datos se usa en otro hilo para no frenar al resto de la API
    if not await asyncio.to_thread(guardar):
        raise HTTPException(404, "No existe ese evento")
    return {"ok": True, "evento_id": evento_id, "bytes": len(datos)}


@app.get("/eventos/{evento_id}/captura")
def ver_captura(evento_id: int):
    with db.conectar() as con:
        fila = con.uno("SELECT jpg FROM capturas WHERE evento_id = :id", id=evento_id)
    if not fila:
        raise HTTPException(404, "Ese evento no tiene captura")
    return Response(content=bytes(fila["jpg"]), media_type="image/jpeg")


# --- Señal de vida y salud ---------------------------------------------------

@app.post("/latido")
def recibir_latido(l: Latido):
    """El motor avisa que sigue vivo y procesando video."""
    vigilante.registrar(db.conectar, _ahora())
    return {"ok": True}


@app.get("/vivo")
def vivo():
    """Para que Render sepa que la API está encendida. No toca la base de datos
    (en la nube eso la tendría despierta todo el día) y no pide clave."""
    return {"ok": True}


@app.get("/salud")
def salud():
    try:
        with db.conectar() as con:
            con.uno("SELECT 1 AS ok")
        base = "ok"
    except Exception as e:  # noqa: BLE001
        base = f"error: {e}"
    uso = shutil.disk_usage(".")
    return {
        "api": "ok",
        "base_de_datos": base,
        "tipo_de_base": "postgres" if db.es_postgres() else "sqlite",
        "motor": vigilante.estado_del_motor(_ahora()),  # si el motor está viendo video
        "disco_usado_pct": round(uso.used / uso.total * 100, 1),
    }


# La página web para la familia (carpeta frontend/). Va al final para que las rutas
# de arriba (/estado, /eventos, ...) tengan prioridad sobre ella.
CARPETA_WEB = Path(__file__).parent.parent / "frontend"
if (CARPETA_WEB / "index.html").exists():
    app.mount("/", StaticFiles(directory=CARPETA_WEB, html=True), name="web")

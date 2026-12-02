"""Base de datos de casa-mIA.

- En tu computadora: un archivo SQLite (api/casa.db, o el que diga CASA_DB).
- En la nube (Render): Postgres, si existe la variable DATABASE_URL (por ejemplo, la de Neon).

El resto del código no sabe cuál de las dos se usa: habla con `conectar()` y
escribe las consultas con parámetros por nombre (`:nombre`).
"""
import os
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

RUTA_POR_DEFECTO = Path(__file__).parent / "casa.db"

_motores: dict[str, Engine] = {}


def ruta_db() -> str:
    # Se lee cada vez para poder cambiarla en las pruebas
    return os.environ.get("CASA_DB", str(RUTA_POR_DEFECTO))


def url_db() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        # Neon y Render la dan como postgres:// o postgresql://; SQLAlchemy necesita saber que use psycopg
        for prefijo in ("postgres://", "postgresql://"):
            if url.startswith(prefijo):
                return "postgresql+psycopg://" + url[len(prefijo):]
        return url
    return "sqlite:///" + ruta_db()


def es_postgres() -> bool:
    return url_db().startswith("postgresql")


def _motor() -> Engine:
    url = url_db()
    if url not in _motores:
        if url.startswith("sqlite"):
            _motores[url] = create_engine(url, connect_args={"check_same_thread": False, "timeout": 15})
        else:
            # pool_pre_ping: Neon apaga la base cuando nadie la usa; así se reconecta sola
            _motores[url] = create_engine(url, pool_pre_ping=True, pool_recycle=300)
    return _motores[url]


class Conexion:
    """Una conexión abierta. Todo lo que se haga dentro de `conectar()` se guarda junto, o nada."""

    def __init__(self, con):
        self._con = con

    def uno(self, sql: str, **parametros) -> dict | None:
        fila = self._con.execute(text(sql), parametros).mappings().first()
        return dict(fila) if fila else None

    def todos(self, sql: str, **parametros) -> list[dict]:
        return [dict(f) for f in self._con.execute(text(sql), parametros).mappings().all()]

    def ejecutar(self, sql: str, **parametros) -> int:
        """Para INSERT, UPDATE y DELETE. Devuelve cuántas filas cambió."""
        return self._con.execute(text(sql), parametros).rowcount


@contextmanager
def conectar():
    with _motor().begin() as con:
        yield Conexion(con)


# Las mismas tablas en las dos bases; solo cambian algunos tipos.
_TABLAS_SQLITE = [
    """CREATE TABLE IF NOT EXISTS eventos (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        tipo      TEXT NOT NULL,      -- entrada | salida | correccion | corte
        cantidad  INTEGER NOT NULL,
        origen    TEXT NOT NULL,      -- camara | manual | simulador | sistema
        hora      TEXT NOT NULL,      -- ISO 8601 (en un corte, cuándo empezó)
        anomalia  INTEGER NOT NULL DEFAULT 0,
        nota      TEXT,
        fin       TEXT                -- solo en cortes: cuándo terminó (NULL = sigue el corte)
    )""",
    # Foto del momento de cada entrada o salida. Son imágenes de la familia:
    # viven solo en la base de datos, que no se sube al repositorio.
    """CREATE TABLE IF NOT EXISTS capturas (
        evento_id INTEGER PRIMARY KEY REFERENCES eventos(id),
        jpg       BLOB NOT NULL,
        creada    TEXT NOT NULL       -- ISO 8601, para borrar las viejas
    )""",
    # Última señal de vida guardada de cada componente (por ahora solo "motor")
    """CREATE TABLE IF NOT EXISTS latidos (
        componente TEXT PRIMARY KEY,
        ultima_vez TEXT NOT NULL
    )""",
    # Una sola fila (id = 1) con el estado actual
    """CREATE TABLE IF NOT EXISTS estado (
        id                INTEGER PRIMARY KEY CHECK (id = 1),
        personas          INTEGER NOT NULL,
        confiable         INTEGER NOT NULL,
        motivo_incierto   TEXT,
        ultimo_movimiento TEXT
    )""",
]

_TABLAS_POSTGRES = [
    """CREATE TABLE IF NOT EXISTS eventos (
        id        BIGSERIAL PRIMARY KEY,
        tipo      TEXT NOT NULL,
        cantidad  INTEGER NOT NULL,
        origen    TEXT NOT NULL,
        hora      TEXT NOT NULL,
        anomalia  INTEGER NOT NULL DEFAULT 0,
        nota      TEXT,
        fin       TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS capturas (
        evento_id BIGINT PRIMARY KEY REFERENCES eventos(id),
        jpg       BYTEA NOT NULL,
        creada    TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS latidos (
        componente TEXT PRIMARY KEY,
        ultima_vez TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS estado (
        id                INTEGER PRIMARY KEY CHECK (id = 1),
        personas          INTEGER NOT NULL,
        confiable         INTEGER NOT NULL,
        motivo_incierto   TEXT,
        ultimo_movimiento TEXT
    )""",
]


def iniciar() -> None:
    """Crea las tablas si no existen y pone al día las bases viejas."""
    with conectar() as con:
        for sql in _TABLAS_POSTGRES if es_postgres() else _TABLAS_SQLITE:
            con.ejecutar(sql)
        con.ejecutar(
            "INSERT INTO estado (id, personas, confiable, motivo_incierto, ultimo_movimiento) "
            "VALUES (1, 0, 1, NULL, NULL) ON CONFLICT (id) DO NOTHING"
        )
        # Bases creadas antes de que existieran los cortes no tienen la columna "fin"
        if es_postgres():
            con.ejecutar("ALTER TABLE eventos ADD COLUMN IF NOT EXISTS fin TEXT")
        else:
            columnas = [f["name"] for f in con.todos("PRAGMA table_info(eventos)")]
            if "fin" not in columnas:
                con.ejecutar("ALTER TABLE eventos ADD COLUMN fin TEXT")

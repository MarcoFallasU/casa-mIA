"""Base de datos SQLite: un solo archivo con el estado actual y el historial."""
import os
import sqlite3
from pathlib import Path

RUTA_POR_DEFECTO = Path(__file__).parent / "casa.db"


def ruta_db() -> str:
    # Se lee cada vez para poder cambiarla en las pruebas
    return os.environ.get("CASA_DB", str(RUTA_POR_DEFECTO))


def conectar() -> sqlite3.Connection:
    con = sqlite3.connect(ruta_db())
    con.row_factory = sqlite3.Row
    return con


def iniciar() -> None:
    """Crea las tablas si no existen."""
    with conectar() as con:
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS eventos (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                tipo      TEXT NOT NULL,      -- entrada | salida | correccion | corte
                cantidad  INTEGER NOT NULL,
                origen    TEXT NOT NULL,      -- camara | manual | simulador | sistema
                hora      TEXT NOT NULL,      -- ISO 8601 (en un corte, cuándo empezó)
                anomalia  INTEGER NOT NULL DEFAULT 0,
                nota      TEXT,
                fin       TEXT                -- solo en cortes: cuándo terminó (NULL = sigue el corte)
            );

            -- Foto del momento de cada entrada o salida (la manda el motor). Son
            -- imágenes de la familia: viven solo en este archivo, que no se sube al repositorio.
            CREATE TABLE IF NOT EXISTS capturas (
                evento_id INTEGER PRIMARY KEY REFERENCES eventos(id),
                jpg       BLOB NOT NULL,
                creada    TEXT NOT NULL   -- ISO 8601, para borrar las viejas
            );

            -- Última señal de vida de cada componente (por ahora solo "motor")
            CREATE TABLE IF NOT EXISTS latidos (
                componente TEXT PRIMARY KEY,
                ultima_vez TEXT NOT NULL
            );

            -- Una sola fila (id = 1) con el estado actual
            CREATE TABLE IF NOT EXISTS estado (
                id                INTEGER PRIMARY KEY CHECK (id = 1),
                personas          INTEGER NOT NULL,
                confiable         INTEGER NOT NULL,
                motivo_incierto   TEXT,
                ultimo_movimiento TEXT
            );

            INSERT OR IGNORE INTO estado (id, personas, confiable, motivo_incierto, ultimo_movimiento)
            VALUES (1, 0, 1, NULL, NULL);
            """
        )
        # Bases creadas antes de que existieran los cortes no tienen la columna "fin"
        columnas = [f["name"] for f in con.execute("PRAGMA table_info(eventos)")]
        if "fin" not in columnas:
            con.execute("ALTER TABLE eventos ADD COLUMN fin TEXT")

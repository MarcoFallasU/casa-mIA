import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent.parent))

import main  # noqa: E402

# Para correr las mismas pruebas contra Postgres:
#   $env:CASA_PRUEBAS_POSTGRES = "postgresql://usuario:clave@localhost:5432/basedeprueba"
# Esa base se vacía antes de cada prueba: no uses una con datos reales.
POSTGRES_DE_PRUEBA = os.environ.get("CASA_PRUEBAS_POSTGRES", "")


def _vaciar_postgres():
    import db

    with db.conectar() as con:
        con.ejecutar("DROP TABLE IF EXISTS capturas, latidos, estado, eventos CASCADE")


@pytest.fixture()
def cliente(tmp_path, monkeypatch):
    """Una API con su propia base de datos vacía, sin claves y sin el vigilante de fondo."""
    if POSTGRES_DE_PRUEBA:
        monkeypatch.setenv("DATABASE_URL", POSTGRES_DE_PRUEBA)
        _vaciar_postgres()
    else:
        monkeypatch.delenv("DATABASE_URL", raising=False)
        monkeypatch.setenv("CASA_DB", str(tmp_path / "prueba.db"))
    monkeypatch.setenv("CASA_VIGILANTE_S", "0")
    monkeypatch.setenv("CASA_LATIDO_MAX_S", "60")
    for variable in ("CASA_CLAVE_MOTOR", "CASA_CLAVE_FAMILIA", "CASA_USUARIO", "CASA_EXIGIR_CLAVES"):
        monkeypatch.delenv(variable, raising=False)
    with TestClient(main.app) as c:
        yield c

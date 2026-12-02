import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent.parent))

import main  # noqa: E402


@pytest.fixture()
def cliente(tmp_path, monkeypatch):
    """Una API con su propia base de datos vacía y sin el vigilante de fondo."""
    monkeypatch.setenv("CASA_DB", str(tmp_path / "prueba.db"))
    monkeypatch.setenv("CASA_VIGILANTE_S", "0")
    monkeypatch.setenv("CASA_LATIDO_MAX_S", "60")
    with TestClient(main.app) as c:
        yield c

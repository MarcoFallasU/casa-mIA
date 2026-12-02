import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from entorno import ajustes_de_la_api, cargar_env  # noqa: E402


def test_lee_el_env_sin_pisar_lo_que_ya_existe(tmp_path, monkeypatch):
    monkeypatch.delenv("CASA_PRUEBA_A", raising=False)
    monkeypatch.setenv("CASA_PRUEBA_B", "del sistema")
    env = tmp_path / ".env"
    env.write_text(
        "# comentario\n\nCASA_PRUEBA_A = \"hola\"\nCASA_PRUEBA_B=del archivo\nlinea rara sin igual\n",
        encoding="utf-8",
    )
    cargar_env(env)
    import os

    assert os.environ["CASA_PRUEBA_A"] == "hola"
    assert os.environ["CASA_PRUEBA_B"] == "del sistema"


def test_si_no_hay_env_no_pasa_nada(tmp_path):
    cargar_env(tmp_path / "no-existe.env")


def test_la_direccion_del_env_manda_sobre_el_config(monkeypatch):
    monkeypatch.setenv("CASA_API_URL", "https://casa-mia.onrender.com/")
    monkeypatch.setenv("CASA_CLAVE_MOTOR", "secreta")
    assert ajustes_de_la_api("http://localhost:8000") == ("https://casa-mia.onrender.com", "secreta")


def test_sin_env_se_usa_el_config_y_no_hay_clave(monkeypatch):
    monkeypatch.delenv("CASA_API_URL", raising=False)
    monkeypatch.delenv("CASA_CLAVE_MOTOR", raising=False)
    assert ajustes_de_la_api("http://localhost:8000") == ("http://localhost:8000", None)

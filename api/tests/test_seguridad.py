import base64

import pytest
from fastapi.testclient import TestClient

import db
import main
import seguridad

MOTOR = "clave-del-motor-de-prueba"
FAMILIA = "contraseña-familia"


def basic(usuario, clave):
    return {"Authorization": "Basic " + base64.b64encode(f"{usuario}:{clave}".encode()).decode()}


@pytest.fixture()
def con_claves(cliente, monkeypatch):
    """La misma API de las pruebas, pero con las dos claves puestas, como en la nube."""
    monkeypatch.setenv("CASA_CLAVE_MOTOR", MOTOR)
    monkeypatch.setenv("CASA_CLAVE_FAMILIA", FAMILIA)
    monkeypatch.setenv("CASA_USUARIO", "familia")
    return cliente


FAMILIA_OK = basic("familia", FAMILIA)
MOTOR_OK = {"X-Clave-Motor": MOTOR}
EVENTO = {"tipo": "entrada", "cantidad": 1, "origen": "camara"}


# --- Sin claves configuradas (tu computadora): todo abierto, como antes -------

def test_sin_claves_todo_queda_abierto(cliente):
    assert cliente.get("/").status_code == 200
    assert cliente.get("/estado").status_code == 200
    assert cliente.post("/eventos", json=EVENTO).status_code == 201


# --- La familia --------------------------------------------------------------

def test_la_pagina_y_el_estado_piden_contrasena(con_claves):
    for ruta in ("/", "/estado", "/eventos", "/docs", "/salud"):
        r = con_claves.get(ruta)
        assert r.status_code == 401, ruta
        assert r.headers["www-authenticate"].startswith("Basic")


def test_con_la_contrasena_correcta_si_entra(con_claves):
    assert con_claves.get("/", headers=FAMILIA_OK).status_code == 200
    assert con_claves.get("/estado", headers=FAMILIA_OK).json()["personas"] == 0


def test_contrasena_o_usuario_incorrectos(con_claves):
    assert con_claves.get("/estado", headers=basic("familia", "otra")).status_code == 401
    assert con_claves.get("/estado", headers=basic("intruso", FAMILIA)).status_code == 401
    assert con_claves.get("/estado", headers={"Authorization": "Basic esto-no-es-base64!!"}).status_code == 401
    assert con_claves.get("/estado", headers={"Authorization": "Bearer algo"}).status_code == 401


def test_la_familia_puede_corregir_el_numero(con_claves):
    r = con_claves.post("/estado/corregir", json={"personas": 3}, headers=FAMILIA_OK)
    assert r.status_code == 200 and r.json()["personas"] == 3


# --- El motor ----------------------------------------------------------------

def test_el_motor_necesita_su_clave(con_claves):
    assert con_claves.post("/eventos", json=EVENTO).status_code == 401
    assert con_claves.post("/eventos", json=EVENTO, headers={"X-Clave-Motor": "mala"}).status_code == 401
    assert con_claves.post("/latido", json={}).status_code == 401


def test_con_su_clave_el_motor_manda_eventos_fotos_y_latidos(con_claves):
    r = con_claves.post("/eventos", json=EVENTO, headers=MOTOR_OK)
    assert r.status_code == 201
    foto = con_claves.put(
        f"/eventos/{r.json()['id']}/captura",
        content=b"\xff\xd8 foto",
        headers={**MOTOR_OK, "Content-Type": "image/jpeg"},
    )
    assert foto.status_code == 201
    assert con_claves.post("/latido", json={}, headers=MOTOR_OK).status_code == 200


def test_la_contrasena_de_la_familia_no_sirve_para_mandar_eventos(con_claves):
    assert con_claves.post("/eventos", json=EVENTO, headers=FAMILIA_OK).status_code == 401


def test_la_clave_del_motor_no_sirve_para_ver_la_pagina(con_claves):
    assert con_claves.get("/estado", headers=MOTOR_OK).status_code == 401


# --- Rutas públicas y arranque -----------------------------------------------

def test_vivo_no_pide_clave_ni_toca_la_base(con_claves, monkeypatch):
    def prohibido():
        raise AssertionError("/vivo no debe usar la base de datos")

    monkeypatch.setattr(db, "conectar", prohibido)
    assert con_claves.get("/vivo").json() == {"ok": True}


def test_en_la_nube_no_arranca_sin_claves(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("CASA_DB", str(tmp_path / "x.db"))
    monkeypatch.setenv("CASA_VIGILANTE_S", "0")
    monkeypatch.setenv("CASA_EXIGIR_CLAVES", "1")
    monkeypatch.setenv("CASA_CLAVE_MOTOR", MOTOR)
    monkeypatch.delenv("CASA_CLAVE_FAMILIA", raising=False)
    with pytest.raises(RuntimeError, match="CASA_CLAVE_FAMILIA"):
        with TestClient(main.app):
            pass


def test_rutas_del_motor():
    assert seguridad.es_ruta_del_motor("POST", "/eventos")
    assert seguridad.es_ruta_del_motor("POST", "/latido")
    assert seguridad.es_ruta_del_motor("PUT", "/eventos/12/captura")
    assert not seguridad.es_ruta_del_motor("GET", "/eventos")
    assert not seguridad.es_ruta_del_motor("GET", "/eventos/12/captura")
    assert not seguridad.es_ruta_del_motor("PUT", "/eventos/abc/captura")

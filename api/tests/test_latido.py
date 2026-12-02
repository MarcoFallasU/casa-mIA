from datetime import datetime, timedelta

import db
import latido


def ahora():
    return datetime.now().astimezone()


def revisar_en(segundos_despues: float, max_s: float = 60) -> bool:
    """Corre la revisión como si hubieran pasado `segundos_despues` desde ahora."""
    with db.conectar() as con:
        return latido.revisar(con, ahora() + timedelta(seconds=segundos_despues), max_s)


def test_sin_senal_nunca_no_hay_corte(cliente):
    assert cliente.get("/salud").json()["motor"]["estado"] == "sin datos"
    assert revisar_en(10_000) is False
    assert cliente.get("/estado").json()["confiable"] is True
    assert cliente.get("/eventos").json() == []


def test_latido_deja_al_motor_ok(cliente):
    assert cliente.post("/latido", json={"componente": "motor"}).status_code == 200
    motor = cliente.get("/salud").json()["motor"]
    assert motor["estado"] == "ok"
    assert motor["segundos_sin_senal"] < 5


def test_latido_sin_cuerpo_cuenta_como_motor(cliente):
    assert cliente.post("/latido", json={}).status_code == 200
    assert cliente.get("/salud").json()["motor"]["estado"] == "ok"


def test_componente_desconocido_se_rechaza(cliente):
    assert cliente.post("/latido", json={"componente": "microondas"}).status_code == 422


def test_con_senal_reciente_no_pasa_nada(cliente):
    cliente.post("/latido", json={})
    assert revisar_en(30) is False
    assert cliente.get("/estado").json()["confiable"] is True


def test_sin_senal_abre_un_corte_y_marca_incierto(cliente):
    cliente.post("/latido", json={})
    assert revisar_en(120) is True

    estado = cliente.get("/estado").json()
    assert estado["confiable"] is False
    assert "sin señal del motor" in estado["motivo_incierto"]

    historial = cliente.get("/eventos").json()
    assert [e["tipo"] for e in historial] == ["corte"]
    assert historial[0]["fin"] is None


def test_revisar_varias_veces_no_duplica_el_corte(cliente):
    cliente.post("/latido", json={})
    revisar_en(120)
    revisar_en(130)
    revisar_en(500)
    assert [e["tipo"] for e in cliente.get("/eventos").json()] == ["corte"]


def test_al_volver_la_senal_el_corte_se_cierra_y_sigue_incierto(cliente):
    cliente.post("/latido", json={})
    revisar_en(120)
    cliente.post("/latido", json={})  # vuelve el motor

    corte = cliente.get("/eventos").json()[0]
    assert corte["tipo"] == "corte" and corte["fin"] is not None

    estado = cliente.get("/estado").json()
    assert estado["confiable"] is False
    assert "hubo un corte" in estado["motivo_incierto"]
    assert cliente.get("/salud").json()["motor"]["estado"] == "ok"


def test_corregir_despues_del_corte_vuelve_a_confiable(cliente):
    cliente.post("/latido", json={})
    revisar_en(120)
    cliente.post("/latido", json={})
    cliente.post("/estado/corregir", json={"personas": 2})
    estado = cliente.get("/estado").json()
    assert estado["confiable"] is True and estado["personas"] == 2


def test_corregir_durante_un_corte_no_vuelve_a_confiable(cliente):
    cliente.post("/latido", json={})
    revisar_en(120)
    cliente.post("/estado/corregir", json={"personas": 2})
    revisar_en(130)  # el motor sigue sin dar señal
    assert cliente.get("/estado").json()["confiable"] is False


def test_un_corte_nuevo_despues_de_cerrar_el_anterior_abre_otro(cliente):
    cliente.post("/latido", json={})
    revisar_en(120)
    cliente.post("/latido", json={})
    revisar_en(300)
    tipos = [e["tipo"] for e in cliente.get("/eventos").json()]
    assert tipos == ["corte", "corte"]


def test_los_conteos_siguen_funcionando_durante_un_corte(cliente):
    cliente.post("/latido", json={})
    revisar_en(120)
    cliente.post("/eventos", json={"tipo": "entrada", "cantidad": 1, "origen": "camara"})
    assert cliente.get("/estado").json()["personas"] == 1


def test_base_vieja_sin_columna_fin_se_actualiza(tmp_path, monkeypatch):
    import sqlite3

    ruta = tmp_path / "vieja.db"
    con = sqlite3.connect(ruta)
    con.execute(
        "CREATE TABLE eventos (id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT NOT NULL, cantidad INTEGER NOT NULL, "
        "origen TEXT NOT NULL, hora TEXT NOT NULL, anomalia INTEGER NOT NULL DEFAULT 0, nota TEXT)"
    )
    con.commit()
    con.close()

    monkeypatch.setenv("CASA_DB", str(ruta))
    db.iniciar()
    with db.conectar() as c:
        columnas = [f["name"] for f in c.execute("PRAGMA table_info(eventos)")]
    assert "fin" in columnas

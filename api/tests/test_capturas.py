from datetime import datetime, timedelta

import db
import main

JPEG = b"\xff\xd8\xff\xe0" + b"x" * 200   # basta con que empiece como un JPEG


def crear_evento(cliente, tipo="entrada"):
    r = cliente.post("/eventos", json={"tipo": tipo, "cantidad": 1, "origen": "camara"})
    assert r.status_code == 201
    return r.json()["id"]


def subir(cliente, evento_id, datos=JPEG):
    return cliente.put(f"/eventos/{evento_id}/captura", content=datos, headers={"Content-Type": "image/jpeg"})


def test_crear_evento_devuelve_su_id(cliente):
    a = crear_evento(cliente)
    b = crear_evento(cliente, "salida")
    assert isinstance(a, int) and b == a + 1


def test_subir_y_ver_la_captura(cliente):
    evento_id = crear_evento(cliente)
    r = subir(cliente, evento_id)
    assert r.status_code == 201 and r.json()["bytes"] == len(JPEG)

    foto = cliente.get(f"/eventos/{evento_id}/captura")
    assert foto.status_code == 200
    assert foto.headers["content-type"] == "image/jpeg"
    assert foto.content == JPEG


def test_el_historial_dice_que_eventos_tienen_captura(cliente):
    con_foto = crear_evento(cliente)
    sin_foto = crear_evento(cliente, "salida")
    subir(cliente, con_foto)
    historial = {e["id"]: e for e in cliente.get("/eventos").json()}
    assert historial[con_foto]["tiene_captura"] is True
    assert historial[sin_foto]["tiene_captura"] is False


def test_captura_de_evento_que_no_existe(cliente):
    assert subir(cliente, 9999).status_code == 404


def test_ver_captura_que_no_existe(cliente):
    evento_id = crear_evento(cliente)
    assert cliente.get(f"/eventos/{evento_id}/captura").status_code == 404


def test_solo_acepta_jpeg(cliente):
    evento_id = crear_evento(cliente)
    assert subir(cliente, evento_id, b"\x89PNG esto no es un jpeg").status_code == 415
    assert subir(cliente, evento_id, b"").status_code == 415


def test_rechaza_capturas_enormes(cliente):
    evento_id = crear_evento(cliente)
    enorme = b"\xff\xd8" + b"x" * (main.MAX_CAPTURA_BYTES + 1)
    assert subir(cliente, evento_id, enorme).status_code == 413


def test_subir_otra_vez_reemplaza_la_captura(cliente):
    evento_id = crear_evento(cliente)
    subir(cliente, evento_id)
    nueva = b"\xff\xd8 otra foto"
    subir(cliente, evento_id, nueva)
    assert cliente.get(f"/eventos/{evento_id}/captura").content == nueva


def test_las_capturas_viejas_se_borran_solas(cliente):
    vieja = crear_evento(cliente)
    subir(cliente, vieja)
    # Se hace pasar la captura por una de hace 40 días
    hace_40 = (datetime.now().astimezone() - timedelta(days=40)).isoformat()
    with db.conectar() as con:
        con.ejecutar("UPDATE capturas SET creada = :c WHERE evento_id = :e", c=hace_40, e=vieja)

    nueva = crear_evento(cliente)
    subir(cliente, nueva)  # al guardar una nueva se borran las de más de 30 días

    assert cliente.get(f"/eventos/{vieja}/captura").status_code == 404
    assert cliente.get(f"/eventos/{nueva}/captura").status_code == 200
    # El evento en sí no se borra, solo su foto
    assert any(e["id"] == vieja for e in cliente.get("/eventos").json())

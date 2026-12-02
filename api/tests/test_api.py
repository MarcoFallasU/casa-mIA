def evento(cliente, tipo, cantidad=1):
    return cliente.post("/eventos", json={"tipo": tipo, "cantidad": cantidad, "origen": "simulador"})


def test_estado_inicial(cliente):
    r = cliente.get("/estado").json()
    assert r["personas"] == 0
    assert r["hay_alguien"] is False
    assert r["confiable"] is True


def test_entradas_y_salidas(cliente):
    evento(cliente, "entrada", 4)
    r = cliente.get("/estado").json()
    assert r["personas"] == 4 and r["hay_alguien"] is True
    evento(cliente, "salida", 4)
    r = cliente.get("/estado").json()
    assert r["personas"] == 0 and r["hay_alguien"] is False
    assert r["confiable"] is True


def test_salida_con_cero_es_anomalia_y_no_baja_de_cero(cliente):
    r = evento(cliente, "salida", 1).json()
    assert r["anomalia"] is True
    assert r["personas"] == 0
    assert r["confiable"] is False
    historial = cliente.get("/eventos").json()
    assert historial[0]["anomalia"] is True


def test_corregir_vuelve_a_confiable(cliente):
    evento(cliente, "salida", 1)  # deja el estado incierto
    r = cliente.post("/estado/corregir", json={"personas": 2}).json()
    assert r["personas"] == 2 and r["confiable"] is True
    assert cliente.get("/eventos").json()[0]["tipo"] == "correccion"


def test_historial_viene_del_mas_nuevo_al_mas_viejo(cliente):
    evento(cliente, "entrada")
    evento(cliente, "salida")
    tipos = [e["tipo"] for e in cliente.get("/eventos?limite=10").json()]
    assert tipos == ["salida", "entrada"]


def test_datos_invalidos_se_rechazan(cliente):
    r = cliente.post("/eventos", json={"tipo": "baile", "cantidad": 1, "origen": "camara"})
    assert r.status_code == 422
    r = cliente.post("/eventos", json={"tipo": "entrada", "cantidad": 0, "origen": "camara"})
    assert r.status_code == 422


def test_la_pagina_web_se_sirve_en_la_raiz(cliente):
    r = cliente.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "casa-mIA" in r.text


def test_la_pagina_no_tapa_las_rutas_de_la_api(cliente):
    assert cliente.get("/estado").headers["content-type"].startswith("application/json")
    assert cliente.get("/salud").json()["api"] == "ok"
    assert cliente.get("/docs").status_code == 200


def test_salud(cliente):
    r = cliente.get("/salud").json()
    assert r["api"] == "ok" and r["base_de_datos"] == "ok"

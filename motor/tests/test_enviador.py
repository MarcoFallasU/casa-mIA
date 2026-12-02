import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent.parent))

from cliente_api import EnviadorEventos  # noqa: E402

FOTO = b"\xff\xd8 foto"


class Respuesta:
    def __init__(self, datos=None, falla=None):
        self._datos = datos or {}
        self._falla = falla

    def raise_for_status(self):
        if self._falla:
            raise self._falla

    def json(self):
        return self._datos


class ApiFalsa:
    """Anota lo que le llega. Puede fallar las primeras veces."""

    def __init__(self, fallas_post=0, error_post=requests.ConnectionError, fallas_put=0):
        self.posts, self.puts = [], []
        self.fallas_post, self.error_post, self.fallas_put = fallas_post, error_post, fallas_put

    def post(self, url, json=None, **kw):
        if self.fallas_post > 0:
            self.fallas_post -= 1
            raise self.error_post("falla de prueba")
        self.posts.append((url, json))
        return Respuesta({"id": 7})

    def put(self, url, data=None, headers=None, **kw):
        if self.fallas_put > 0:
            self.fallas_put -= 1
            raise requests.ConnectionError("falla de prueba")
        self.puts.append((url, data, headers["Content-Type"]))
        return Respuesta()


def enviador(api):
    return EnviadorEventos("http://api", post=api.post, put=api.put, dormir=lambda s: None)


def item(tipo="entrada", foto=FOTO):
    return (tipo, 1, "2026-12-02T10:00:00-06:00", foto)


def test_manda_el_evento_y_despues_la_captura_con_su_id():
    api = ApiFalsa()
    assert enviador(api).procesar(item()) is True
    assert api.posts == [
        ("http://api/eventos", {"tipo": "entrada", "cantidad": 1, "origen": "camara", "hora": "2026-12-02T10:00:00-06:00"})
    ]
    assert api.puts == [("http://api/eventos/7/captura", FOTO, "image/jpeg")]


def test_sin_captura_solo_manda_el_evento():
    api = ApiFalsa()
    enviador(api).procesar(item(foto=None))
    assert len(api.posts) == 1 and api.puts == []


def test_si_no_hay_conexion_reintenta_y_llega():
    api = ApiFalsa(fallas_post=2)   # falla 2 veces, la 3.a llega
    assert enviador(api).procesar(item()) is True
    assert len(api.posts) == 1 and len(api.puts) == 1


def test_si_nunca_hay_conexion_se_rinde_sin_caerse(capsys):
    api = ApiFalsa(fallas_post=99)
    assert enviador(api).procesar(item()) is False
    assert api.puts == []
    assert "No se pudo mandar el evento" in capsys.readouterr().out


def test_si_la_api_tarda_no_reintenta_para_no_contar_doble():
    api = ApiFalsa(fallas_post=1, error_post=requests.Timeout)
    assert enviador(api).procesar(item()) is False
    assert api.posts == []   # no hubo segundo intento


def test_si_falla_la_captura_el_evento_igual_cuenta():
    api = ApiFalsa(fallas_put=99)
    assert enviador(api).procesar(item()) is True
    assert len(api.posts) == 1 and api.puts == []


def test_el_hilo_manda_lo_que_esta_en_la_fila():
    api = ApiFalsa()
    e = enviador(api)
    e.iniciar()
    e.enviar("entrada", FOTO)
    e.enviar("salida", None)
    e.detener(esperar_s=5)
    assert [p[1]["tipo"] for p in api.posts] == ["entrada", "salida"]
    assert len(api.puts) == 1


def test_con_clave_la_manda_en_el_evento_y_en_la_captura():
    vistos = []

    def post(url, json=None, headers=None, **kw):
        vistos.append(("post", headers))
        return Respuesta({"id": 7})

    def put(url, data=None, headers=None, **kw):
        vistos.append(("put", headers))
        return Respuesta()

    e = EnviadorEventos("http://api", clave="secreta", post=post, put=put, dormir=lambda s: None)
    e.procesar(item())
    assert vistos[0] == ("post", {"X-Clave-Motor": "secreta"})
    assert vistos[1] == ("put", {"X-Clave-Motor": "secreta", "Content-Type": "image/jpeg"})


def test_clave_rechazada_avisa_claro(capsys):
    class Rechazo(requests.HTTPError):
        pass

    def post(url, **kw):
        error = Rechazo("401")
        error.response = type("R", (), {"status_code": 401})()
        return Respuesta(falla=error)

    e = EnviadorEventos("http://api", clave="mala", post=post, put=None, dormir=lambda s: None)
    assert e.procesar(item()) is False
    assert "CASA_CLAVE_MOTOR" in capsys.readouterr().out


def test_la_hora_es_la_del_evento_no_la_del_envio():
    api = ApiFalsa()
    e = enviador(api)
    e.enviar("entrada")
    tipo, cantidad, hora, foto = e._fila.get()
    assert tipo == "entrada" and "T" in hora   # se guardó la hora al dejarlo en la fila

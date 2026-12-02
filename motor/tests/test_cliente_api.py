import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent.parent))

from cliente_api import Latidos  # noqa: E402


class Respuesta:
    def raise_for_status(self):
        pass


def test_no_manda_nada_si_no_ha_llegado_video():
    llamadas = []
    l = Latidos("http://x", post=lambda *a, **k: llamadas.append(a) or Respuesta())
    assert l._mandar_si_hay_video() is False
    assert llamadas == []


def test_manda_la_senal_si_hay_video():
    llamadas = []
    l = Latidos("http://x", post=lambda url, **k: llamadas.append((url, k["json"])) or Respuesta())
    l.cuadro_procesado()
    assert l._mandar_si_hay_video() is True
    assert llamadas == [("http://x/latido", {"componente": "motor"})]


def test_con_clave_la_manda_en_el_latido():
    vistos = []
    l = Latidos("http://x", clave="secreta", post=lambda url, **k: vistos.append(k["headers"]) or Respuesta())
    l.cuadro_procesado()
    l._mandar_si_hay_video()
    assert vistos == [{"X-Clave-Motor": "secreta"}]


def test_se_calla_si_el_video_se_corto():
    llamadas = []
    l = Latidos("http://x", max_sin_cuadros_s=0, post=lambda *a, **k: llamadas.append(a) or Respuesta())
    l.cuadro_procesado()
    import time

    time.sleep(0.01)  # ya pasó más del máximo sin cuadros nuevos
    assert l._mandar_si_hay_video() is False
    assert llamadas == []


def test_si_la_api_no_responde_no_se_cae(capsys):
    def post_roto(*a, **k):
        raise requests.ConnectionError("sin conexion")

    l = Latidos("http://x", post=post_roto)
    l.cuadro_procesado()
    assert l._mandar_si_hay_video() is False
    assert l._mandar_si_hay_video() is False
    salida = capsys.readouterr().out
    assert salida.count("No se pudo mandar la señal de vida") == 1  # avisa una sola vez

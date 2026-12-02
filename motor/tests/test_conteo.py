import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from conteo import ContadorPorZonas  # noqa: E402

R, A, V = {"rosa"}, {"amarilla"}, {"verde"}
NADA = set()


def nuevo():
    return ContadorPorZonas(afuera="rosa", adentro="verde")


def recorrer(c, pasos, id_persona=1):
    """Devuelve la lista de eventos que salen al pasar por esas zonas, en orden."""
    return [e for zonas in pasos if (e := c.actualizar(id_persona, zonas))]


def test_entrada_rosa_amarilla_verde():
    assert recorrer(nuevo(), [R, R, A, V, V]) == ["entrada"]


def test_entrada_sin_pasar_por_la_amarilla_ni_por_ninguna():
    assert recorrer(nuevo(), [R, NADA, V]) == ["entrada"]
    assert recorrer(nuevo(), [R, V]) == ["entrada"]


def test_salida_verde_amarilla_rosa():
    assert recorrer(nuevo(), [V, A, R, R]) == ["salida"]


def test_tocar_rosa_y_devolverse_no_cuenta():
    assert recorrer(nuevo(), [R, A, R, NADA, R]) == []


def test_tocar_verde_y_devolverse_no_cuenta():
    assert recorrer(nuevo(), [V, A, V, NADA, V]) == []


def test_si_toca_las_dos_a_la_vez_cuenta_cuando_deja_la_de_afuera():
    c = nuevo()
    assert c.actualizar(1, R) is None
    assert c.actualizar(1, {"rosa", "verde"}) is None     # todavía toca la rosa
    assert c.actualizar(1, V) == "entrada"                # ya dejó de tocarla


def test_la_zona_amarilla_sola_no_pone_en_proceso():
    c = nuevo()
    assert recorrer(c, [A, A, NADA]) == []
    assert not c.en_proceso(1)


def test_en_proceso_desde_que_toca_rosa_o_verde():
    c = nuevo()
    c.actualizar(1, A)
    assert not c.en_proceso(1)
    c.actualizar(1, R)
    assert c.en_proceso(1) and c.primera_zona(1) == "rosa"
    c.actualizar(2, V)
    assert c.en_proceso(2) and c.primera_zona(2) == "verde"


def test_entra_y_se_devuelve_cuenta_entrada_y_luego_salida():
    assert recorrer(nuevo(), [R, V, V, A, R]) == ["entrada", "salida"]


def test_no_cuenta_dos_veces_el_mismo_cruce():
    assert recorrer(nuevo(), [R, V, V, V, V]) == ["entrada"]


def test_personas_distintas_no_se_mezclan():
    c = nuevo()
    assert c.actualizar(1, R) is None
    assert c.actualizar(2, V) is None
    assert c.actualizar(1, V) == "entrada"
    assert c.actualizar(2, R) == "salida"


def test_zonas_iguales_dan_error():
    with pytest.raises(ValueError):
        ContadorPorZonas("rosa", "rosa")

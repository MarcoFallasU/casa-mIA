import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from cruce import DetectorDeCruces, Linea  # noqa: E402

# Línea horizontal en y = 100. "positivo" = abajo = adentro.
LINEA = Linea(0, 100, 200, 100)


def nuevo(adentro="positivo"):
    return DetectorDeCruces(LINEA, adentro=adentro, margen_px=10)


def recorrer(detector, ys, id_persona=1):
    return [e for y in ys if (e := detector.actualizar(id_persona, 50, y))]


def test_entrada():
    assert recorrer(nuevo(), [60, 80, 95, 105, 120, 140]) == ["entrada"]


def test_salida():
    assert recorrer(nuevo(), [140, 120, 105, 95, 80, 60]) == ["salida"]


def test_adentro_negativo_invierte_los_lados():
    assert recorrer(nuevo("negativo"), [60, 140]) == ["salida"]


def test_tocar_la_linea_y_devolverse_no_cuenta():
    # Llega hasta la zona de umbral (95 a 105) pero nunca pasa al otro lado
    assert recorrer(nuevo(), [60, 80, 98, 102, 98, 80, 60]) == []


def test_quedarse_en_el_umbral_no_cuenta():
    assert recorrer(nuevo(), [60, 97, 103, 99, 101, 100]) == []


def test_saltar_de_un_lado_a_otro_en_un_cuadro_cuenta():
    assert recorrer(nuevo(), [50, 150]) == ["entrada"]


def test_persona_que_aparece_ya_adentro_no_cuenta():
    assert recorrer(nuevo(), [150, 160, 170]) == []


def test_dos_personas_se_siguen_por_separado():
    d = nuevo()
    assert d.actualizar(1, 50, 60) is None
    assert d.actualizar(2, 50, 140) is None
    assert d.actualizar(1, 50, 140) == "entrada"
    assert d.actualizar(2, 50, 60) == "salida"

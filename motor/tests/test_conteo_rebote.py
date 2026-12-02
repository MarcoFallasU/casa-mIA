"""Pruebas de las protecciones contra saltos: confirmación y espera."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from conteo import ContadorPorZonas  # noqa: E402

R, A, V = {"rosa"}, {"amarilla"}, {"verde"}
NADA = set()


def contador(confirmar_s=0.5, espera_s=3.0):
    return ContadorPorZonas("rosa", "verde", confirmar_s=confirmar_s, espera_s=espera_s)


def correr(c, pasos, id_persona=1):
    """pasos: lista de (segundo, zonas). Devuelve [(segundo, evento), ...]."""
    return [(t, e) for t, zonas in pasos if (e := c.actualizar(id_persona, zonas, t))]


# --- Confirmación ---------------------------------------------------------

def test_no_cuenta_hasta_que_se_cumple_el_tiempo_de_confirmacion():
    c = contador(espera_s=0)
    pasos = [(0.0, R), (0.1, V), (0.3, V), (0.5, V), (0.6, V), (0.7, V)]
    assert correr(c, pasos) == [(0.6, "entrada")]  # V desde 0.1, confirma a los 0.5 s


def test_si_se_devuelve_antes_de_confirmar_no_cuenta():
    c = contador(espera_s=0)
    pasos = [(0.0, R), (0.1, V), (0.2, V), (0.3, R), (0.4, R)]
    assert correr(c, pasos) == []


def test_al_devolverse_la_confirmacion_empieza_de_cero():
    c = contador(espera_s=0)
    pasos = [(0.0, R), (0.1, V), (0.3, R), (0.4, V), (0.8, V), (0.95, V)]
    # V otra vez desde 0.4: confirma recién a los 0.9
    assert correr(c, pasos) == [(0.95, "entrada")]


def test_un_parpadeo_en_el_hueco_entre_zonas_no_cancela():
    c = contador(espera_s=0)
    pasos = [(0.0, R), (0.1, V), (0.2, NADA), (0.3, V), (0.7, V)]
    assert correr(c, pasos) == [(0.7, "entrada")]


def test_con_confirmacion_en_cero_cuenta_enseguida():
    c = contador(confirmar_s=0, espera_s=0)
    assert correr(c, [(0.0, R), (0.1, V)]) == [(0.1, "entrada")]


# --- Espera después de un evento -----------------------------------------

def test_el_caso_entrada_salida_entrada_salida():
    """Una persona entra, la detección salta atrás y adelante, y luego sale de verdad."""
    c = contador(confirmar_s=0, espera_s=3)
    pasos = [
        (0.0, R),
        (1.0, V),    # entra
        (1.5, R),    # salto falso hacia afuera
        (2.0, V),    # salto falso de vuelta
        (2.5, V),
        (10.0, V),   # se queda un rato adentro
        (11.0, R),   # sale de verdad
        (12.0, R),
    ]
    assert correr(c, pasos) == [(1.0, "entrada"), (11.0, "salida")]


def test_lo_que_pasa_durante_la_espera_se_ignora_pero_no_cambia_el_estado():
    c = contador(confirmar_s=0, espera_s=3)
    correr(c, [(0.0, R), (1.0, V)])
    assert c.primera_zona(1) == "verde"
    c.actualizar(1, R, 1.5)          # durante la espera
    assert c.primera_zona(1) == "verde"


def test_pasada_la_espera_la_salida_real_si_cuenta():
    c = contador(confirmar_s=0, espera_s=3)
    pasos = [(0.0, R), (1.0, V), (4.5, R)]   # la espera termina a los 4.0
    assert correr(c, pasos) == [(1.0, "entrada"), (4.5, "salida")]


def test_la_espera_es_por_persona():
    c = contador(confirmar_s=0, espera_s=3)
    c.actualizar(1, R, 0.0)
    c.actualizar(2, V, 0.0)
    assert c.actualizar(1, V, 1.0) == "entrada"
    assert c.actualizar(2, R, 1.5) == "salida"   # la persona 2 no está en espera


def test_confirmacion_y_espera_juntas():
    c = contador(confirmar_s=0.5, espera_s=3)
    pasos = [
        (0.0, R), (0.5, V), (0.7, V), (1.1, V),     # entrada confirmada a los 1.0 s
        (1.5, R), (1.7, V),                          # saltos durante la espera: ignorados
        (6.0, V), (7.0, R), (7.2, R), (7.6, R),      # salida de verdad, confirmada a los 0.5 s
    ]
    assert correr(c, pasos) == [(1.1, "entrada"), (7.6, "salida")]

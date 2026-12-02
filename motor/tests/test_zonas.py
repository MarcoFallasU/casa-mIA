import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from zonas import crear_zonas, zona_de  # noqa: E402

# Imagen de 200 x 100 píxeles
CONFIG = {
    "amarilla": [[0.0, 0.4], [1.0, 0.4], [1.0, 0.6], [0.0, 0.6]],   # franja del medio
    "rosa": [[0.0, 0.0], [1.0, 0.0], [1.0, 0.5], [0.0, 0.5]],       # arriba (se pisa con la amarilla)
    "verde": [[0.0, 0.6], [1.0, 0.6], [1.0, 1.0], [0.0, 1.0]],      # abajo
}


def zonas():
    return crear_zonas(CONFIG, 200, 100)


def test_cada_punto_cae_en_su_zona():
    z = zonas()
    assert zona_de(z, 100, 20) == "rosa"
    assert zona_de(z, 100, 50) == "amarilla"
    assert zona_de(z, 100, 80) == "verde"


def test_si_se_pisan_gana_la_primera_del_config():
    # y = 45 está en la amarilla (40 a 60) y en la rosa (0 a 50): gana la amarilla
    assert zona_de(zonas(), 100, 45) == "amarilla"


def test_fuera_de_todas_las_zonas():
    z = crear_zonas({"a": [[0.1, 0.1], [0.2, 0.1], [0.2, 0.2]]}, 200, 100)
    assert zona_de(z, 150, 90) is None


def test_zona_con_menos_de_tres_puntos_da_error():
    with pytest.raises(ValueError):
        crear_zonas({"mala": [[0, 0], [1, 1]]}, 200, 100)

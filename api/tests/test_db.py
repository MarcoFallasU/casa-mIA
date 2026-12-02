import db


def test_sin_database_url_usa_sqlite(monkeypatch, tmp_path):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("CASA_DB", str(tmp_path / "a.db"))
    assert db.url_db().startswith("sqlite:///")
    assert not db.es_postgres()


def test_la_direccion_de_neon_o_render_se_adapta_a_psycopg(monkeypatch):
    for dada in (
        "postgres://u:c@servidor/base?sslmode=require",
        "postgresql://u:c@servidor/base?sslmode=require",
    ):
        monkeypatch.setenv("DATABASE_URL", dada)
        assert db.url_db() == "postgresql+psycopg://u:c@servidor/base?sslmode=require"
        assert db.es_postgres()


def test_una_direccion_ya_completa_se_deja_igual(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:c@servidor/base")
    assert db.url_db() == "postgresql+psycopg://u:c@servidor/base"

from app.core.config import Settings


def test_hosted_postgres_url_uses_psycopg2_driver():
    for url in ("postgresql://u:p@host/db?sslmode=require", "postgres://u:p@host/db"):
        assert Settings(database_url=url).database_url.startswith(
            "postgresql+psycopg2://u:p@host/db"
        )


def test_explicit_driver_url_is_kept():
    url = "postgresql+psycopg2://u:p@db:5432/x"
    assert Settings(database_url=url).database_url == url

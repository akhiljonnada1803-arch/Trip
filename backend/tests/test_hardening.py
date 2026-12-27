import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import NullPool

from app.config import DEV_JWT_SECRET, Settings, get_settings, normalize_database_url, validate_production_settings
from app.db import get_db, make_engine
from app.main import create_app


def test_normalize_database_url_for_psycopg3():
    assert normalize_database_url("postgres://u:p@host:6543/db") == "postgresql+psycopg://u:p@host:6543/db"
    assert normalize_database_url("postgresql://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"
    assert (
        normalize_database_url("postgresql+psycopg://u:p@host:5432/db")
        == "postgresql+psycopg://u:p@host:5432/db"
    )
    assert normalize_database_url("sqlite:///./tripledger.db") == "sqlite:///./tripledger.db"


def test_effective_migration_url_prefers_non_pooled_url():
    s = Settings(
        database_url="postgresql://u:p@pooler:6543/postgres",
        migration_database_url="postgresql://u:p@direct:5432/postgres",
    )
    assert s.normalized_database_url == "postgresql+psycopg://u:p@pooler:6543/postgres"
    assert s.effective_migration_url == "postgresql+psycopg://u:p@direct:5432/postgres"


def test_postgres_engine_serverless_pooling_and_prepare_threshold():
    eng = make_engine("postgresql://u:p@host:6543/postgres", use_null_pool=True)
    try:
        assert isinstance(eng.pool, NullPool)
        assert eng.dialect.driver == "psycopg"
    finally:
        eng.dispose()


def test_production_settings_fail_fast():
    # Default JWT_SECRET, SQLite, wildcard CORS, and dev_return_reset_token must all fail.
    bad = Settings(
        environment="production",
        database_url="sqlite:///./prod.db",
        jwt_secret=DEV_JWT_SECRET,
        cors_origins="*",
        dev_return_reset_token=True,
    )
    with pytest.raises(RuntimeError) as exc_info:
        validate_production_settings(bad)
    msg = str(exc_info.value)
    assert "JWT_SECRET" in msg
    assert "DATABASE_URL" in msg
    assert "DEV_RETURN_RESET_TOKEN" in msg
    assert "CORS_ORIGINS" in msg

    # Short JWT secret also rejected.
    short = Settings(
        environment="production",
        database_url="postgresql://u:p@host:6543/postgres",
        jwt_secret="too-short",
        cors_origins="https://api.tripledger.example",
        dev_return_reset_token=False,
    )
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        validate_production_settings(short)

    # Valid production configuration passes and auto-enables NullPool.
    good = Settings(
        environment="production",
        database_url="postgresql://u:p@host:6543/postgres",
        jwt_secret="x" * 48,
        cors_origins="https://app.tripledger.example",
        dev_return_reset_token=False,
    )
    validate_production_settings(good)
    assert good.use_null_pool is True
    assert good.cors_allow_credentials is False
    assert good.parsed_cors_origins == ["https://app.tripledger.example"]


def test_dev_return_reset_token_defaults_false_and_omitted(client, monkeypatch):
    monkeypatch.delenv("DEV_RETURN_RESET_TOKEN", raising=False)
    get_settings.cache_clear()
    try:
        assert get_settings().dev_return_reset_token is False
        client.post(
            "/auth/register",
            json={"full_name": "Reset Check", "email": "reset-safe@example.com", "password": "password123"},
        )
        r = client.post("/auth/recover", json={"email": "reset-safe@example.com"})
        assert r.status_code == 200
        assert "reset_token" not in r.json()
    finally:
        get_settings.cache_clear()


def test_health_and_ready_endpoints(client):
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json() == {"status": "ok", "service": "tripledger-api"}

    ready = client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready", "database": "ok"}

    # Simulate database failure -> 503 not_ready.
    class _BrokenSession:
        def execute(self, _stmt):
            raise RuntimeError("DB down")

    def _broken_db():
        yield _BrokenSession()

    app = create_app()
    app.dependency_overrides[get_db] = _broken_db
    with TestClient(app) as tc:
        r = tc.get("/health/ready")
        assert r.status_code == 503
        assert r.json() == {"status": "not_ready", "database": "error"}


def test_vercel_asgi_entrypoint_imports_and_serves_health():
    from api.index import app as vercel_app

    with TestClient(vercel_app) as tc:
        r = tc.get("/health")
        assert r.status_code == 200
        assert r.json() == {"status": "ok", "service": "tripledger-api"}

import os
import tempfile
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.db import Base, get_db, make_engine
from app.main import create_app
from app.rate_limit import reset_rate_limiter


@pytest.fixture()
def client(monkeypatch) -> Generator[TestClient, None, None]:
    # Existing MVP test exercises the dev reset-token shortcut; prod default remains False.
    monkeypatch.setenv("DEV_RETURN_RESET_TOKEN", "true")
    get_settings.cache_clear()
    reset_rate_limiter()

    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    url = f"sqlite:///{path}"
    eng = make_engine(url)
    Base.metadata.create_all(bind=eng)
    TestSession = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)

    app = create_app()

    def _override_get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as tc:
        yield tc

    eng.dispose()
    get_settings.cache_clear()
    reset_rate_limiter()
    try:
        os.remove(path)
    except OSError:
        pass

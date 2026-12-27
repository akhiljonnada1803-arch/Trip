from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.config import get_settings, is_sqlite, normalize_database_url


class Base(DeclarativeBase):
    pass


def make_engine(database_url: str, *, use_null_pool: bool | None = None):
    normalized = normalize_database_url(database_url)
    sqlite = is_sqlite(normalized)
    kwargs: dict = {"future": True}

    if sqlite:
        kwargs["connect_args"] = {"check_same_thread": False}
    else:
        # Disable psycopg3 server-side prepared statements for PgBouncer transaction poolers (e.g., Supabase port 6543).
        kwargs["connect_args"] = {"prepare_threshold": None}
        if use_null_pool:
            kwargs["poolclass"] = NullPool
        else:
            kwargs["pool_pre_ping"] = True

    eng = create_engine(normalized, **kwargs)
    if sqlite:
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_conn, _conn_record):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()
    return eng


_settings = get_settings()
engine = make_engine(_settings.database_url, use_null_pool=_settings.use_null_pool)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def for_update(db: Session, query):
    """Apply SELECT ... FOR UPDATE on PostgreSQL; no-op on SQLite (single-writer)."""
    bind = db.get_bind()
    if bind is not None and bind.dialect.name != "sqlite":
        return query.with_for_update()
    return query


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings, is_sqlite, validate_production_settings
from app.db import Base, engine, get_db
from app import models  # noqa: F401 - register ORM metadata
from app.routers import auth, commitments, drive, expenses, funds, members, memories, settlements, stops, tickets, trips


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    validate_production_settings(settings)
    # Never run DDL automatically in production or on PostgreSQL; use Alembic migrations instead.
    if not settings.is_production and is_sqlite(settings.normalized_database_url):
        Base.metadata.create_all(bind=engine)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    validate_production_settings(settings)
    app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.parsed_cors_origins,
        allow_credentials=settings.cors_allow_credentials,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health", tags=["health"])
    def health() -> dict:
        return {"status": "ok", "service": "tripledger-api"}

    @app.get("/health/ready", tags=["health"])
    def health_ready(db: Session = Depends(get_db)):
        try:
            db.execute(text("SELECT 1"))
            return {"status": "ready", "database": "ok"}
        except Exception:
            return JSONResponse(status_code=503, content={"status": "not_ready", "database": "error"})

    app.include_router(auth.router)
    app.include_router(drive.router)
    app.include_router(trips.router)
    app.include_router(members.router)
    app.include_router(commitments.router)
    app.include_router(expenses.router)
    app.include_router(funds.router)
    app.include_router(memories.router)
    app.include_router(tickets.router)
    app.include_router(stops.router)
    app.include_router(settlements.router)
    return app


app = create_app()

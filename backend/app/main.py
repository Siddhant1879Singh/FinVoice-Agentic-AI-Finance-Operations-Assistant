"""FastAPI application entrypoint for FinVoice."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.routes import (
    analytics,
    approvals,
    assistant,
    auth,
    evaluation,
    invoices,
    payments,
    policies,
    reconciliation,
    settings_routes,
    vendors,
    voice,
)
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.redis_client import get_cache_client
from app.database.base import Base
from app.database.seed import seed_database
from app.database.session import SessionLocal, engine
from app.services.storage import get_storage_provider

settings = get_settings()
configure_logging("DEBUG" if settings.debug else "INFO")
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.ensure_storage_dirs()
    if settings.app_env in ("development", "test"):
        Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            summary = seed_database(db)
            logger.info("Startup seed check: %s", summary)
    else:
        logger.info("Starting FinVoice in %s mode (run Alembic migrations before startup).", settings.app_env)
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="FinVoice — Agentic AI Finance Employee API",
        description=(
            "Production-grade multi-agent financial operations, RAG, OCR "
            "reconciliation, HITL approvals, and voice AI."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    @app.get("/health", tags=["System"])
    def health_check():
        cache = get_cache_client()
        return {
            "status": "healthy",
            "app": settings.app_name,
            "version": "2.0.0",
            "environment": settings.app_env,
            "redis_connected": cache.is_redis_connected,
        }

    @app.get("/ready", tags=["System"])
    def readiness_check():
        cache = get_cache_client()
        db_ok = False
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
                db_ok = True
        except Exception as exc:
            logger.warning("Readiness DB check failed: %s", exc)

        storage_info = get_storage_provider().health_check()
        storage_ok = storage_info.get("status") == "ok"
        all_ok = db_ok and storage_ok

        payload = {
            "status": "ready" if all_ok else "not_ready",
            "database": "ok" if db_ok else "unavailable",
            "storage": storage_info,
            "redis_connected": cache.is_redis_connected,
        }
        if not all_ok:
            return JSONResponse(status_code=503, content=payload)
        return payload

    # Core financial operations
    app.include_router(auth.router)
    app.include_router(invoices.router)
    app.include_router(vendors.router)
    app.include_router(payments.router)
    app.include_router(approvals.router)

    # AI assistant & policies
    app.include_router(assistant.router)
    app.include_router(policies.router)

    # Analytics & observability
    app.include_router(analytics.router)

    # Evaluation
    app.include_router(evaluation.router)

    # Configuration
    app.include_router(settings_routes.router)

    # Multi-Source Reconciliation
    app.include_router(reconciliation.router)

    # Voice AI
    app.include_router(voice.router)

    return app


app = create_app()


from contextlib import asynccontextmanager
import logging

import sentry_sdk
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from config import settings, setup_logging
from db import init_db
from limiter import limiter
from api.chat import router as chat_router
from api.jurisprudencia import router as jurisprudencia_router
from api.lawyers import router as lawyers_router
from api.search import router as search_router
from api.sources import router as sources_router

logger = setup_logging()

if settings.sentry_dsn:
    sentry_sdk.init(dsn=settings.sentry_dsn, environment=settings.environment, traces_sample_rate=0.2)


async def _auto_seed_rag() -> None:
    if not settings.auto_seed:
        return
    from sqlalchemy import text
    from db import engine

    async with engine.connect() as conn:
        result = await conn.execute(text("SELECT COUNT(*) FROM legal_chunks"))
        count = result.scalar() or 0
    if count > 0:
        logger.info("legal_chunks has %s rows — auto-seed skipped", count)
        return
    logger.info("legal_chunks empty — running auto-seed")
    import sys
    from pathlib import Path

    scripts_dir = Path(__file__).resolve().parent.parent / "scripts"
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    from seed_rag import seed  # noqa: WPS433

    seed()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    try:
        await _auto_seed_rag()
    except Exception as exc:
        logger.warning("Auto-seed failed (run scripts/seed_rag.py manually): %s", exc)
    logger.info("LexAI API started (environment=%s)", settings.environment)
    yield
    logger.info("LexAI API shutting down")


app = FastAPI(
    title="LexAI API",
    summary="Trabalho Final — Construção de APIs para Inteligência Artificial (UFG)",
    description=(
        "API de informação em direito trabalhista dos EUA com dois serviços de IA: "
        "(1) agente conversacional com RAG e LLM; "
        "(2) busca semântica local sobre fontes jurídicas indexadas."
    ),
    version="1.0.0",
    contact={
        "name": "LexAI — Heitor Morak",
        "url": "https://github.com/heitormorak/lexai-api",
    },
    license_info={"name": "MIT"},
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

origins = ["*"] if settings.environment == "development" else settings.allowed_origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Authorization", "X-API-Key"],
)

API_V1 = "/api/v1"
app.include_router(chat_router, prefix=API_V1)
app.include_router(search_router, prefix=API_V1)
app.include_router(lawyers_router, prefix=API_V1)
app.include_router(sources_router, prefix=API_V1)
app.include_router(jurisprudencia_router, prefix=API_V1)


def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
    )
    schema.setdefault("components", {}).setdefault("securitySchemes", {})["ApiKeyAuth"] = {
        "type": "apiKey",
        "in": "header",
        "name": "X-API-Key",
        "description": "API token configured in API_TOKEN environment variable",
    }
    for path, methods in schema.get("paths", {}).items():
        if path.endswith("/health"):
            continue
        for method in methods.values():
            if isinstance(method, dict):
                method.setdefault("security", [{"ApiKeyAuth": []}])
    app.openapi_schema = schema
    return app.openapi_schema


app.openapi = custom_openapi


@app.get(
    "/api/v1/health",
    tags=["health"],
    summary="Health check",
    description="Public endpoint for uptime monitoring (no authentication required).",
)
async def health():
    logger.info("GET /api/v1/health — ok")
    return {"status": "ok", "service": "LexAI API", "version": "1.0.0"}

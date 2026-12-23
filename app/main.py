"""SwitchOne FastAPI application: API, static dashboard and first-start tasks."""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import APP_NAME, VERSION, config, db
from app.api.routes import router
from app.classifier.model import get_model
from app.logging_setup import get_logger, log_event, setup_logging
from app.providers.registry import build_providers
from app.services import evaluation
from app.services.traffic import seed_database
from app.settings_store import get_settings

log = get_logger("app")


async def _first_start(state: dict[str, Any]) -> None:
    """Empty database: seed sample traffic, then run the quality eval in the background."""
    state["seeding"] = True
    try:
        summary = await seed_database()
        state["seed_summary"] = summary
    except Exception as exc:  # noqa: BLE001 - the app keeps working without seed data
        log_event(log, "seed.failed", error=str(exc))
    finally:
        state["seeding"] = False
    try:
        evaluation.start_background_eval()
    except Exception as exc:  # noqa: BLE001
        log_event(log, "eval.start_failed", error=str(exc))


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    setup_logging(config.log_level())
    db.init_db()
    db.mark_stale_evals()
    bundle = get_model()
    # Warm the Ollama availability cache so the first routed request does not wait on it.
    try:
        await build_providers(get_settings()).real["ollama"].available()
    except Exception as exc:  # noqa: BLE001 - a failed probe just means "unavailable"
        log_event(log, "ollama.probe_failed", error=str(exc))
    state: dict[str, Any] = {"seeding": False, "seed_summary": None, "started_at": time.time()}
    app.state.switchone = state
    tasks: list[asyncio.Task] = []
    if config.seed_on_start() and db.count_requests() == 0:
        log_event(log, "first_start", action="seeding sample traffic, then running the quality eval")
        tasks.append(asyncio.create_task(_first_start(state)))
    log_event(
        log,
        "app.started",
        app=APP_NAME,
        version=VERSION,
        database=str(config.db_path()),
        classifier_cv_accuracy=bundle.get("cv_accuracy"),
        cors=bool(config.cors_origins()),
    )
    yield
    for t in tasks:
        t.cancel()
    log_event(log, "app.stopped", app=APP_NAME)


def create_app() -> FastAPI:
    app = FastAPI(
        title=APP_NAME,
        version=VERSION,
        description=f"{APP_NAME} is a cost-aware LLM router.",
        lifespan=lifespan,
    )

    origins = config.cors_origins()
    if origins:  # CORS is off unless SWITCHONE_CORS_ORIGINS is set
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])

    @app.middleware("http")
    async def access_log(request: Request, call_next):  # type: ignore[no-untyped-def]
        request_id = uuid.uuid4().hex[:12]
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        # FastAPI's /docs and /redoc pages load Swagger/ReDoc assets from a CDN, so they skip the strict CSP.
        if request.url.path not in ("/docs", "/redoc", "/docs/oauth2-redirect"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                "font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; "
                "frame-ancestors 'none'"
            )
        if not request.url.path.startswith("/static"):
            # Path and status only: bodies (prompts, keys) are never logged here.
            log_event(
                log, "http.request", request_id=request_id, method=request.method, path=request.url.path,
                status=response.status_code, duration_ms=round((time.perf_counter() - started) * 1000, 1),
            )
        return response

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        log_event(log, "http.unhandled_error", path=request.url.path, error=exc.__class__.__name__)
        return JSONResponse(status_code=500, content={"detail": "Internal error. Check the SwitchOne server log."})

    app.include_router(router)
    app.mount("/static", StaticFiles(directory=config.STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(config.STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})

    return app


app = create_app()

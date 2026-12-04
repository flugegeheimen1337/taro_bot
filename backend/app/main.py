import logging
import mimetypes
import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.api.admin import router as admin_router
from app.api.hooks import router as hooks_router
from app.api.legal import router as legal_router
from app.api.user import router as user_router
from app.config import assert_runtime_safe, get_settings
from app.db import SessionLocal, engine
from app.deps import client_ip
from app.errors import AppError
from app.limiter import limit_for, limiter
from app.services.seed import seed_database
from app.services.subscriptions import process_expirations

log = logging.getLogger("arcana")
CSRF_EXEMPT = {"/api/v1/max/webhook", "/api/v1/payments/yookassa/webhook"}


def run_migrations() -> None:
    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    command.upgrade(config, "head")


def _expiry_loop(stop: threading.Event) -> None:
    while not stop.is_set():
        db = SessionLocal()
        try:
            process_expirations(db)
            db.commit()
        except Exception:
            db.rollback()
            log.exception("Не удалось обновить подписки")
        finally:
            db.close()
        stop.wait(600)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    assert_runtime_safe(settings)
    Path(settings.media_root).mkdir(parents=True, exist_ok=True)
    if os.getenv("RUN_MIGRATIONS", "true").lower() == "true":
        run_migrations()
    if settings.seed_on_start:
        db = SessionLocal()
        try:
            seed_database(db)
            db.commit()
        finally:
            db.close()
    from app.services.max_client import MaxClient

    MaxClient().ensure_subscription()
    stop = threading.Event()
    thread = threading.Thread(target=_expiry_loop, args=(stop,), daemon=True, name="subscription-expiry")
    thread.start()
    yield
    stop.set()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Ночная Аркана", docs_url=None if settings.is_production else "/api/docs", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-Requested-With"],
    )

    @app.middleware("http")
    async def protect(request: Request, call_next):
        if request.method in {"POST", "PUT", "PATCH", "DELETE"} and request.url.path not in CSRF_EXEMPT:
            if request.headers.get("x-requested-with") != "XMLHttpRequest":
                return JSONResponse({"detail": "Запрос отклонён"}, status_code=403)
        if settings.rate_limit_enabled and request.url.path.startswith("/api/"):
            limit, window = limit_for(request.url.path, request.method)
            if not limiter.allow(f"{client_ip(request)}:{request.url.path}", limit, window):
                return JSONResponse({"detail": "Слишком много запросов"}, status_code=429)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return response

    @app.exception_handler(AppError)
    async def app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse({"detail": exc.detail}, status_code=exc.status)

    @app.get("/api/v1/health")
    def health() -> dict:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "ok"}

    app.include_router(legal_router)
    app.include_router(user_router)
    app.include_router(admin_router)
    app.include_router(hooks_router)
    media = Path(settings.media_root)
    media.mkdir(parents=True, exist_ok=True)
    # В slim-образе нет записи webp в mime.types, а nosniff запрещает браузеру угадывать тип.
    mimetypes.add_type("image/webp", ".webp")
    app.mount("/media", StaticFiles(directory=str(media)), name="media")
    return app


app = create_app()

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.api import admin, auth, bookings, catalog, notifications
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.session import engine

logger = logging.getLogger("ticketflow")


@asynccontextmanager
async def lifespan(app):
    yield
    await engine.dispose()


app = FastAPI(
    title="TicketFlow API",
    version="0.1.0",
    lifespan=lifespan,
    description="Event discovery, temporary seat holds and simulated checkout. Prices are integer paise.",
)
settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token", "Idempotency-Key"],
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = str(uuid.uuid4())
    started = time.monotonic()
    origin = request.headers.get("origin")
    if request.method not in {"GET", "HEAD", "OPTIONS"} and origin and origin not in settings.allowed_origins:
        return JSONResponse(
            status_code=403,
            content={"error": {"code": "origin_rejected", "message": "This origin is not allowed."}},
        )
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    if request.url.path.startswith("/api/auth") or request.cookies:
        response.headers["Cache-Control"] = "no-store"
    logger.info(
        "%s %s %s %.3fs request_id=%s",
        request.method,
        request.url.path,
        response.status_code,
        time.monotonic() - started,
        request_id,
    )
    return response


@app.exception_handler(AppError)
async def app_error(request, exc):
    return JSONResponse(status_code=exc.status, content={"error": {"code": exc.code, "message": exc.message}})


@app.exception_handler(IntegrityError)
async def integrity_error(request, exc):
    logger.warning("Database constraint rejected %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=409,
        content={"error": {"code": "conflict", "message": "This change conflicts with an existing record."}},
    )


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    fields = [".".join(str(part) for part in error["loc"][1:]) for error in exc.errors()]
    return JSONResponse(
        status_code=422,
        content={
            "error": {"code": "validation_error", "message": "Check the request fields.", "fields": fields}
        },
    )


@app.get("/api/health", tags=["Operations"])
async def health():
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
    return {"status": "ok"}


app.include_router(auth.router, prefix="/api")
app.include_router(catalog.router, prefix="/api")
app.include_router(bookings.router, prefix="/api")
app.include_router(admin.router, prefix="/api")

app.include_router(notifications.router, prefix="/api")

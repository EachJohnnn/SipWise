"""Application scaffold: register API routers, error handlers and the built frontend."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .database import connect, initialize
from .errors import DomainError
from .routers import cocktails, personal
from .schemas import Health
from .services.journal import backfill_estimates
from .services.cocktail_service import UpstreamInvalidResponseError, UpstreamUnavailableError, cache_only


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    initialize()
    backfill_estimates()
    yield


app = FastAPI(title="SipWise API", version="0.1.0", lifespan=lifespan)
app.include_router(cocktails.router, prefix="/api/v1")
app.include_router(personal.router, prefix="/api/v1")


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = {
        404: "NOT_FOUND",
        409: "DRAFT_EXPIRED",
        422: "VALIDATION_ERROR",
        502: "UPSTREAM_INVALID_RESPONSE",
        503: "UPSTREAM_UNAVAILABLE",
    }.get(exc.status_code, "REQUEST_ERROR")
    return JSONResponse(
        {"error": {"code": code, "message": str(exc.detail)}},
        status_code=exc.status_code,
        headers=exc.headers,
    )


@app.exception_handler(DomainError)
async def business_error(request: Request, exc: DomainError) -> JSONResponse:
    return await http_error(request, StarletteHTTPException(exc.status, str(exc)))


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": "VALIDATION_ERROR", "message": "Check the request fields"}},
        status_code=422,
    )


@app.exception_handler(UpstreamInvalidResponseError)
async def invalid_upstream_response(request: Request, exc: UpstreamInvalidResponseError) -> JSONResponse:
    return await http_error(request, StarletteHTTPException(502, str(exc)))


@app.exception_handler(UpstreamUnavailableError)
async def unavailable_upstream(request: Request, exc: UpstreamUnavailableError) -> JSONResponse:
    return await http_error(request, StarletteHTTPException(503, str(exc)))


@app.get("/api/v1/health", tags=["health"])
def health() -> Health:
    with connect() as connection:
        connection.execute("SELECT 1 FROM cocktails LIMIT 1").fetchone()
    return Health(catalog="cache_only" if cache_only() else "live")


# Hash-based Vue navigation also works on reload when serving the production build.
frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if (frontend_dist / "index.html").is_file():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")

import logging
from pathlib import Path
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from dotenv import dotenv_values
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.dependencies import APIError
from app.api.routes.health import process_router, router as health_router
from app.api.routes.ml import router as ml_router
from app.api.routes.image import ImageUploadLimit, router as image_router
from app.api.routes.voice import VoiceUploadLimit, router as voice_router
from app.api.routes.owner import router as owner_router
from app.api.routes.team import router as team_router
from app.api.routes.dashboard import directory, router as dashboard_router
from app.api.routes.profiles import router as profiles_router
from app.api.routes.pipeline import router as pipeline_router
from app.api.routes.workflow import router as workflow_router
from app.core.config import Settings, get_settings, parse_cors_origins
from app.core.rate_limit import ProfileRateLimitMiddleware
from app.schemas.api import ErrorDetail, ErrorEnvelope
from app.services.queue_events import QueueEvents
from app.services.ml_service import MLService

logger = logging.getLogger("fastapi_service")


def create_app(
    settings: Settings | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    initial_settings = settings

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.settings = initial_settings or get_settings()
        application.state.queue_events = QueueEvents()
        application.state.ml_service = MLService(application.state.settings.ml_engine_dir)
        application.state.http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(application.state.settings.request_timeout_seconds),
            transport=transport,
            follow_redirects=False,
        )
        try:
            yield
        finally:
            await application.state.http_client.aclose()

    application = FastAPI(
        title="Zenith Voice-of-Store API",
        description="Authenticated API for the Zenith Voice-of-Store application.",
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    origins_value = (
        settings.cors_origins
        if settings
        else os.getenv("CORS_ORIGINS")
        or dotenv_values(Path(__file__).resolve().parents[1] / ".env").get("CORS_ORIGINS")
        or "http://localhost:3000,http://127.0.0.1:3000"
    )
    application.add_middleware(VoiceUploadLimit)
    application.add_middleware(ImageUploadLimit)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=parse_cors_origins(origins_value),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Accept",
            "X-Pipeline-Key",
        ],
    )
    application.add_middleware(ProfileRateLimitMiddleware)

    @application.exception_handler(APIError)
    async def api_error_handler(_: Request, error: APIError) -> JSONResponse:
        body = ErrorEnvelope(
            error=ErrorDetail(code=error.code, message=error.message),
        )
        return JSONResponse(
            status_code=error.status_code,
            content=body.model_dump(),
        )

    @application.exception_handler(RequestValidationError)
    async def validation_error_handler(
        _: Request,
        error: RequestValidationError,
    ) -> JSONResponse:
        body = ErrorEnvelope(
            error=ErrorDetail(
                code="validation_error",
                message="Request validation failed.",
            ),
        )
        return JSONResponse(status_code=422, content=body.model_dump())

    @application.exception_handler(Exception)
    async def unexpected_error_handler(_: Request, error: Exception) -> JSONResponse:
        logger.exception("Unhandled API error (%s).", type(error).__name__)
        body = ErrorEnvelope(
            error=ErrorDetail(
                code="internal_error",
                message="An unexpected server error occurred.",
            ),
        )
        return JSONResponse(status_code=500, content=body.model_dump())

    application.include_router(health_router)
    application.include_router(process_router, prefix="/api/v1")
    application.include_router(ml_router, prefix="/api/v1")
    application.include_router(profiles_router, prefix="/api/v1")
    application.include_router(pipeline_router, prefix="/api")
    application.include_router(workflow_router, prefix="/api/v1")
    application.include_router(directory, prefix="/api/v1")
    application.include_router(voice_router, prefix="/api/v1")
    application.include_router(image_router, prefix="/api/v1")
    application.include_router(owner_router, prefix="/api/v1")
    application.include_router(team_router, prefix="/api/v1")
    application.include_router(dashboard_router, prefix="/api/v1")
    return application


app = create_app()


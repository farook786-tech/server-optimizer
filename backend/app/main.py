from contextlib import asynccontextmanager
from typing import AsyncGenerator
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.app.api.router import api_router
from backend.app.core.config import settings
from backend.app.core.logging import (
    StructuredLoggingMiddleware,
    logger,
    request_id_ctx_var,
    setup_logging,
)
from backend.app.core.security import SecurityHeadersAndRateLimitMiddleware


import asyncio
from backend.app.core.database import init_db
from backend.app.core.redis import redis_service
from backend.app.services.telemetry_buffer import telemetry_buffer
from backend.app.monitoring import grafana_exporter


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application lifespan context manager.
    Cleanly handles startup and shutdown sequences for database pools,
    Redis connections, Prometheus scrapers, and background telemetry workers.
    """
    # 1. Startup
    setup_logging(log_level=settings.LOG_LEVEL, app_env=settings.APP_ENV)
    logger.info(
        f"Starting {settings.APP_NAME} in [{settings.APP_ENV.upper()}] environment...",
        extra={"app_env": settings.APP_ENV, "debug": settings.DEBUG}
    )

    try:
        settings.validate_production_secrets()
    except Exception as sec_exc:
        logger.critical(f"Production security validation failed: {sec_exc}")
        raise

    try:
        await init_db()
    except Exception as db_exc:
        logger.error(f"Database initialization exception: {db_exc}")
        if settings.is_production:
            raise

    try:
        await redis_service.connect()
    except Exception as redis_exc:
        logger.warning(f"Redis startup connection notice: {redis_exc}")

    # Start live telemetry background sampling task
    collector_task = asyncio.create_task(
        telemetry_buffer.start_telemetry_collector_worker(
            interval_seconds=float(settings.COLLECTOR_INTERVAL_SECONDS)
        )
    )
    grafana_task = asyncio.create_task(grafana_exporter.run()) if grafana_exporter.enabled() else None
    try:
        yield
    finally:
        # 2. Shutdown
        logger.info(f"Shutting down {settings.APP_NAME} services...")
        telemetry_buffer.stop_telemetry_collector_worker()
        tasks = [collector_task] + ([grafana_task] if grafana_task else [])
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await redis_service.disconnect()


def create_app() -> FastAPI:
    """
    FastAPI Application Factory.
    Configures middleware, routers, exception handlers, and security headers.
    """
    app = FastAPI(
        title=settings.APP_NAME,
        description="InfraMind - Real-Time Production AIOps Engineering Platform",
        version="1.0.0",
        docs_url="/docs" if not settings.is_production else None,
        redoc_url="/redoc" if not settings.is_production else None,
        openapi_url="/openapi.json" if not settings.is_production else None,
        lifespan=lifespan,
    )

    # 1. Security Headers & Rate Limiting Middleware
    app.add_middleware(
        SecurityHeadersAndRateLimitMiddleware,
        max_requests_per_minute=settings.RATE_LIMIT_REQUESTS_PER_MINUTE,
    )

    # 2. Structured Logging Middleware
    app.add_middleware(StructuredLoggingMiddleware)

    # 2. CORS Middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS if isinstance(settings.CORS_ORIGINS, list) else [settings.CORS_ORIGINS],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 3. Centralized Exception Handlers
    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        req_id = request_id_ctx_var.get()
        logger.warning(
            f"Validation error on {request.method} {request.url.path}: {exc.errors()}",
            extra={"request_id": req_id, "path": request.url.path, "status_code": 422}
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Invalid request payload or parameters",
                    "details": exc.errors(),
                },
                "request_id": req_id,
            },
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        req_id = request_id_ctx_var.get()
        logger.warning(
            f"HTTP {exc.status_code} error on {request.method} {request.url.path}: {exc.detail}",
            extra={"request_id": req_id, "path": request.url.path, "status_code": exc.status_code}
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": f"HTTP_{exc.status_code}",
                    "message": exc.detail,
                    "details": None,
                },
                "request_id": req_id,
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        req_id = request_id_ctx_var.get()
        logger.critical(
            f"Unhandled server exception on {request.method} {request.url.path}: {str(exc)}",
            exc_info=True,
            extra={"request_id": req_id, "path": request.url.path, "status_code": 500}
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": {
                    "code": "INTERNAL_SERVER_ERROR",
                    "message": "An unexpected internal server error occurred.",
                    "details": str(exc) if settings.DEBUG else None,
                },
                "request_id": req_id,
            },
        )

    # 4. Include API Router
    app.include_router(api_router, prefix=settings.API_V1_STR)

    return app


app = create_app()

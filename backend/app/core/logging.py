import json
import logging
import sys
import time
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Callable, Optional
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

# Context variable for correlating async request logs
request_id_ctx_var: ContextVar[Optional[str]] = ContextVar("request_id", default=None)


class StructuredJSONFormatter(logging.Formatter):
    """
    Production JSON log formatter outputting machine-parseable structured telemetry logs.
    """
    def format(self, record: logging.LogRecord) -> str:
        log_record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_ctx_var.get() or getattr(record, "request_id", None),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }

        # Include HTTP metrics if present in extra attributes
        for attr in ("method", "path", "status_code", "duration_ms", "client_ip"):
            if hasattr(record, attr):
                log_record[attr] = getattr(record, attr)

        # Include exception trace if present
        if record.exc_info:
            log_record["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_record)


def setup_logging(log_level: str = "INFO", app_env: str = "development") -> None:
    """
    Configure root and application loggers.
    """
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level.upper())

    # Remove default handlers
    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(StructuredJSONFormatter())
    root_logger.addHandler(console_handler)

    # Suppress excessive logging from third-party libraries
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


logger = logging.getLogger("inframind")


class StructuredLoggingMiddleware(BaseHTTPMiddleware):
    """
    Middleware that generates/extracts X-Request-ID, measures request duration,
    and emits structured JSON access logs.
    """
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        req_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        token = request_id_ctx_var.set(req_id)
        start_time = time.perf_counter()

        client_ip = request.client.host if request.client else "unknown"
        method = request.method
        path = request.url.path

        try:
            response = await call_next(request)
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            response.headers["X-Request-ID"] = req_id

            try:
                from backend.app.services.observability_service import observability_service
                observability_service.record_request(duration_ms, response.status_code)
            except Exception:
                pass

            logger.info(
                f"{method} {path} - {response.status_code} ({duration_ms}ms)",
                extra={
                    "request_id": req_id,
                    "method": method,
                    "path": path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                    "client_ip": client_ip,
                }
            )
            return response
        except Exception as exc:
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            logger.error(
                f"Unhandled error processing {method} {path}: {str(exc)}",
                exc_info=True,
                extra={
                    "request_id": req_id,
                    "method": method,
                    "path": path,
                    "status_code": 500,
                    "duration_ms": duration_ms,
                    "client_ip": client_ip,
                }
            )
            raise
        finally:
            request_id_ctx_var.reset(token)

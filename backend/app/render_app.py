"""Same-origin SPA and API for the single-container Render beta."""
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from backend.app.main import app

# These legacy self-hosted endpoints expose shared host data or global targets,
# which must not be available to customers of a shared hosted beta.
_LOCAL_ONLY = {
    "/api/servers/self", "/api/metrics/host", "/api/metrics/raw",
    "/api/metrics/targets", "/api/metrics/query", "/api/metrics/query_range",
    "/api/observability/discovery", "/api/simulate",
    "/api/observability/probe-http",
}

@app.middleware("http")
async def hosted_beta_guard(request, call_next):
    path = request.url.path.rstrip("/")
    if path in _LOCAL_ONLY or (path.startswith("/api/servers/") and path.endswith("/heartbeat")):
        return JSONResponse(status_code=403, content={"detail": "Available only in a self-hosted installation."})
    return await call_next(request)

frontend = Path(__file__).resolve().parents[2] / "frontend" / "dist"
app.mount("/", StaticFiles(directory=str(frontend), html=True), name="frontend")

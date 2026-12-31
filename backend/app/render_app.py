"""Same-origin SPA and API for the single-container Render beta."""
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from backend.app.main import app

frontend = Path(__file__).resolve().parents[2] / "frontend" / "dist"
app.mount("/", StaticFiles(directory=str(frontend), html=True), name="frontend")

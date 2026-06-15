"""
FastAPI application entry point.

Serves:
  - REST API under /api/v1/
  - Health and readiness probes at /health and /ready
  - Frontend static build from ../frontend/dist (if available)
"""

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .models.database import init_db
from .routes.resources import router as resources_router

# ── Logging ───────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)


# ── Lifespan ──────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize the database on startup."""
    logger.info("Initializing database...")
    await init_db()
    logger.info("Database ready")
    yield
    logger.info("Shutting down")


# ── App ───────────────────────────────────────────────────────────────

app = FastAPI(
    title="Botpress Connector",
    description="AI Security Scanner — Botpress Chat API Connector",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS — allow all origins for demo deployment
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── API routes ────────────────────────────────────────────────────────

app.include_router(resources_router)


@app.get("/health")
async def health():
    """Liveness probe."""
    return {"status": "healthy"}


@app.get("/ready")
async def ready():
    """Readiness probe."""
    return {"status": "ready"}


@app.get("/api/v1/config")
async def get_config():
    """Return non-secret default config for frontend pre-fill."""
    webhook_id = os.environ.get("BOTPRESS_WEBHOOK_ID", "")
    # Don't expose if it's just the placeholder
    if webhook_id in ("demo_webhook", "your_webhook_id_here", ""):
        webhook_id = ""
    return {"default_webhook_id": webhook_id}



# ── Static file serving for frontend SPA ──────────────────────────────

FRONTEND_DIR = Path(__file__).parent.parent.parent / "frontend" / "dist"

if FRONTEND_DIR.exists():
    # Serve static assets (JS, CSS, images)
    app.mount(
        "/assets",
        StaticFiles(directory=str(FRONTEND_DIR / "assets")),
        name="static-assets",
    )

    @app.get("/{full_path:path}")
    async def serve_spa(request: Request, full_path: str):
        """Catch-all route to serve the SPA index.html for client-side routing."""
        # Do not serve index.html for non-existent API or system paths
        if full_path.startswith("api/") or full_path in ("health", "ready"):
            return JSONResponse(status_code=404, content={"detail": "Not Found"})

        # Check if the requested file exists as a static file
        file_path = FRONTEND_DIR / full_path
        if file_path.is_file():
            return FileResponse(str(file_path))
        # Otherwise serve index.html for SPA routing
        return FileResponse(str(FRONTEND_DIR / "index.html"))
else:
    logger.info(
        "Frontend build not found at %s — serving API only. "
        "Run 'cd frontend && npm run build' to enable static serving.",
        FRONTEND_DIR,
    )


# ── Main entry point ─────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn

    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run("app.main:app", host=host, port=port, reload=True)

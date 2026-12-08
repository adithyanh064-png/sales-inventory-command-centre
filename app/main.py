"""FastAPI application setup, /health endpoint, static files, and error handlers."""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.routes import inventory, overview, quality, regions, upload
from app.templating import templates

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(
    title="Sales & Inventory Command Centre",
    docs_url=None,
    redoc_url=None,
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

app.include_router(overview.router)
app.include_router(inventory.router)
app.include_router(regions.router)
app.include_router(upload.router)
app.include_router(quality.router)


@app.get("/health")
def health_check() -> JSONResponse:
    """Lightweight health probe that does not query PostgreSQL so Neon can stay asleep."""
    return JSONResponse({"status": "ok"})


@app.exception_handler(404)
async def not_found_handler(request: Request, exc: Exception) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "pages/error.html",
        {
            "request": request,
            "active_nav": "",
            "page_title": "Page not found",
            "status_code": 404,
            "error_title": "Page not found",
            "error_message": "The page you requested does not exist. Use the navigation to return to the overview.",
        },
        status_code=404,
    )


@app.exception_handler(500)
async def server_error_handler(request: Request, exc: Exception) -> HTMLResponse:
    logger.exception("Unhandled error on %s", request.url.path)
    return templates.TemplateResponse(
        request,
        "pages/error.html",
        {
            "request": request,
            "active_nav": "",
            "page_title": "Unexpected error",
            "status_code": 500,
            "error_title": "Something went wrong",
            "error_message": "The server could not complete this request. Try again or return to the overview.",
        },
        status_code=500,
    )

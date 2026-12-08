"""CSV upload, validation dry-run, and authenticated load routes."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, Response

from app.config import (
    ALLOWED_FILE_TYPES,
    MAX_UPLOAD_BYTES,
    get_settings,
    verify_upload_key,
)
from app.db import DatabaseUnavailableError, get_engine
from app.pipeline.load import PipelineSummary, process_single_file
from app.templating import is_htmx, templates

router = APIRouter()

SAMPLE_ERRORS_CSV = """transaction_id,sale_date,store_id,product_id,quantity,unit_price,revenue
TXN-DEMO-001,2026-11-30,STR-01,PRD-001,2,42.50,85.00
TXN-DEMO-002,2026-11-30,STR-02,PRD-002,1,48.00,48.00
TXN-DEMO-003,2026-11-30,STR-03,PRD-003,3,38.00,114.00
TXN-DEMO-004,2026-11-30,STR-04,PRD-004,2,44.00,88.00
TXN-DEMO-005,2026-11-30,STR-05,PRD-005,4,46.00,184.00
TXN-DEMO-006,2026-11-30,STR-06,PRD-006,1,39.00,39.00
TXN-DEMO-007,2026-11-30,STR-07,PRD-007,2,45.00,90.00
TXN-DEMO-008,2026-11-30,STR-08,PRD-008,3,52.00,156.00
TXN-DEMO-009,2026-11-30,STR-09,PRD-009,2,36.00,72.00
TXN-DEMO-010,2026-11-30,STR-10,PRD-010,1,49.00,49.00
TXN-DEMO-011,2026-11-30,STR-11,PRD-011,2,43.00,86.00
TXN-DEMO-012,2026-11-30,STR-12,PRD-012,3,55.00,165.00
TXN-DEMO-013,2026-11-30,STR-13,PRD-013,2,95.00,190.00
TXN-DEMO-014,2026-11-30,STR-14,PRD-014,1,88.00,88.00
TXN-DEMO-015,2026-11-30,STR-15,PRD-015,2,92.00,184.00
TXN-DEMO-016,2026-11-30,STR-16,PRD-016,4,85.00,340.00
TXN-DEMO-017,2026-11-30,STR-17,PRD-017,1,98.00,98.00
TXN-DEMO-BAD-01,2026-11-30,STR-999,PRD-001,2,45.00,90.00
TXN-DEMO-BAD-02,2099-05-01,STR-01,PRD-002,3,50.00,150.00
TXN-DEMO-BAD-03,2026-11-30,STR-02,PRD-003,4,60.00,190.00
"""


@router.get("/upload", response_class=HTMLResponse)
def upload_page(request: Request) -> HTMLResponse:
    settings = get_settings()
    return templates.TemplateResponse(
        request,
        "pages/upload.html",
        {
            "request": request,
            "active_nav": "upload",
            "page_title": "Upload CSV data",
            "file_types": ALLOWED_FILE_TYPES,
            "max_mb": MAX_UPLOAD_BYTES // (1024 * 1024),
            "upload_key_configured": bool(settings.upload_key),
            "result": None,
            "upload_error": None,
            "selected_type": "sales",
        },
    )


@router.post("/upload", response_class=HTMLResponse)
async def handle_upload(
    request: Request,
    file_type: str = Form(...),
    action: str = Form("check"),
    upload_key: str = Form(""),
    csv_file: UploadFile = File(...),
) -> HTMLResponse:
    settings = get_settings()
    clean_type = file_type.strip().lower()
    clean_action = "load" if action == "load" else "check"
    upload_error: str | None = None
    result: PipelineSummary | None = None

    filename = (csv_file.filename or "").strip()

    if clean_type not in ALLOWED_FILE_TYPES:
        upload_error = "Select a valid file type (products, stores, sales, inventory, or targets)."
    elif not filename:
        upload_error = "Choose a CSV file before submitting."
    elif not filename.lower().endswith(".csv"):
        upload_error = f"Wrong file type for '{filename}'. Upload a .csv file."
    elif clean_action == "load" and not settings.upload_key:
        upload_error = (
            "Database loading is disabled because UPLOAD_KEY is not set. "
            "You can still use Check file to validate CSVs."
        )
    elif clean_action == "load" and not verify_upload_key(upload_key):
        upload_error = "Wrong upload key. Enter the valid upload key or use Check file."
    else:
        # Check size BEFORE full parsing
        raw_bytes = await csv_file.read(MAX_UPLOAD_BYTES + 1)
        if len(raw_bytes) > MAX_UPLOAD_BYTES:
            upload_error = (
                f"File '{filename}' is too large (exceeds the 5 MB limit). "
                "Use the command line pipeline for full-year bulk loads."
            )
        else:
            try:
                engine = get_engine()
                result = process_single_file(
                    engine,
                    clean_type,
                    raw_bytes,
                    source_label=filename,
                    dry_run=(clean_action == "check"),
                )
            except DatabaseUnavailableError as exc:
                upload_error = str(exc)

    context = {
        "request": request,
        "active_nav": "upload",
        "page_title": "Upload CSV data",
        "file_types": ALLOWED_FILE_TYPES,
        "max_mb": MAX_UPLOAD_BYTES // (1024 * 1024),
        "upload_key_configured": bool(settings.upload_key),
        "result": result,
        "upload_error": upload_error,
        "selected_type": clean_type if clean_type in ALLOWED_FILE_TYPES else "sales",
    }
    template_name = "partials/upload_result.html" if is_htmx(request) else "pages/upload.html"
    return templates.TemplateResponse(request, template_name, context)


@router.get("/upload/sample-errors.csv")
def download_sample_with_errors() -> Response:
    """Serve the 20-row sales sample CSV containing 3 intentional errors (15% < 20% limit)."""
    sample_path = (
        Path(__file__).resolve().parents[2]
        / "data"
        / "sample"
        / "sample_sales_with_errors.csv"
    )
    content = sample_path.read_text(encoding="utf-8") if sample_path.exists() else SAMPLE_ERRORS_CSV
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="sample_sales_with_errors.csv"'},
    )

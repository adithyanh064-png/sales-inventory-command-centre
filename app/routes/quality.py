"""Data quality runs and quarantined row inspection route."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.db import DatabaseUnavailableError, get_session
from app.queries.quality import get_quality_data
from app.templating import is_htmx, templates

router = APIRouter()


@router.get("/quality", response_class=HTMLResponse)
def quality_page(
    request: Request,
    run_id: str = "",
    rule_code: str = "",
    page: int = 1,
) -> HTMLResponse:
    context: dict[str, object] = {
        "request": request,
        "active_nav": "quality",
        "page_title": "Data quality",
        "db_error": None,
        "data": None,
    }

    try:
        with get_session() as session:
            context["data"] = get_quality_data(
                session,
                run_id=run_id,
                rule_code=rule_code,
                page=page,
            )
    except DatabaseUnavailableError as exc:
        context["db_error"] = str(exc)

    template_name = "partials/quality_content.html" if is_htmx(request) else "pages/quality.html"
    return templates.TemplateResponse(request, template_name, context)

"""Overview dashboard route."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.db import DatabaseUnavailableError, get_session
from app.queries.filters import get_filter_options, parse_filters
from app.queries.overview import get_overview_data
from app.templating import is_htmx, templates

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def overview_page(
    request: Request,
    start_date: str | None = None,
    end_date: str | None = None,
    region: str | None = None,
    store_id: str | None = None,
    category: str | None = None,
) -> HTMLResponse:
    filters = parse_filters(start_date, end_date, region, store_id, category)
    context: dict[str, object] = {
        "request": request,
        "active_nav": "overview",
        "page_title": "Sales & inventory overview",
        "filters": filters,
        "db_error": None,
        "filter_options": None,
        "data": None,
    }

    try:
        with get_session() as session:
            options = get_filter_options(session)
            data = get_overview_data(session, filters)
            context["filter_options"] = options
            context["data"] = data
    except DatabaseUnavailableError as exc:
        context["db_error"] = str(exc)

    template_name = "partials/overview_content.html" if is_htmx(request) else "pages/overview.html"
    return templates.TemplateResponse(request, template_name, context)

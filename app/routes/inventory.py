"""Inventory health route with sort, search, pagination, and safe CSV export."""

from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, StreamingResponse

from app.db import DatabaseUnavailableError, get_session
from app.formatting import escape_csv_cell
from app.queries.filters import get_filter_options, parse_filters
from app.queries.inventory import INVENTORY_SORT_ALLOWLIST, get_inventory_page_data
from app.templating import is_htmx, templates

router = APIRouter()


@router.get("/inventory", response_class=HTMLResponse)
def inventory_page(
    request: Request,
    start_date: str | None = None,
    end_date: str | None = None,
    region: str | None = None,
    store_id: str | None = None,
    category: str | None = None,
    q: str = "",
    sort_by: str = "status",
    sort_dir: str = "asc",
    scope: str = "attention",
    page: int = 1,
) -> HTMLResponse:
    filters = parse_filters(start_date, end_date, region, store_id, category)
    safe_sort = sort_by if sort_by in INVENTORY_SORT_ALLOWLIST else "status"
    safe_dir = "desc" if sort_dir.lower() == "desc" else "asc"
    safe_scope = scope if scope in ("attention", "all", "overstock") else "attention"

    context: dict[str, object] = {
        "request": request,
        "active_nav": "inventory",
        "page_title": "Inventory health",
        "filters": filters,
        "q": q.strip(),
        "sort_by": safe_sort,
        "sort_dir": safe_dir,
        "scope": safe_scope,
        "db_error": None,
        "filter_options": None,
        "data": None,
    }

    try:
        with get_session() as session:
            options = get_filter_options(session)
            data = get_inventory_page_data(
                session,
                filters,
                search=q,
                sort_by=safe_sort,
                sort_dir=safe_dir,
                scope=safe_scope,
                page=page,
            )
            context["filter_options"] = options
            context["data"] = data
    except DatabaseUnavailableError as exc:
        context["db_error"] = str(exc)

    template_name = "partials/inventory_content.html" if is_htmx(request) else "pages/inventory.html"
    return templates.TemplateResponse(request, template_name, context)


@router.get("/inventory/export")
def export_inventory_csv(
    region: str | None = None,
    store_id: str | None = None,
    category: str | None = None,
    q: str = "",
    sort_by: str = "status",
    sort_dir: str = "asc",
    scope: str = "attention",
) -> StreamingResponse:
    filters = parse_filters(None, None, region, store_id, category)
    safe_sort = sort_by if sort_by in INVENTORY_SORT_ALLOWLIST else "status"
    safe_dir = "desc" if sort_dir.lower() == "desc" else "asc"
    safe_scope = scope if scope in ("attention", "all", "overstock") else "attention"

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "snapshot_date",
            "region",
            "store_id",
            "store_name",
            "product_id",
            "product_name",
            "category",
            "stock_on_hand",
            "stock_in_transit",
            "reorder_point",
            "avg_daily_units",
            "stock_cover_days",
            "status",
        ]
    )

    try:
        with get_session() as session:
            data = get_inventory_page_data(
                session,
                filters,
                search=q,
                sort_by=safe_sort,
                sort_dir=safe_dir,
                scope=safe_scope,
                for_export=True,
            )
            for row in data.table_rows:
                cover = row["stock_cover_days"]
                cover_str = f"{cover:.1f}" if cover is not None else "No recent sales"
                writer.writerow(
                    [
                        escape_csv_cell(row["snapshot_date"]),
                        escape_csv_cell(row["region"]),
                        escape_csv_cell(row["store_id"]),
                        escape_csv_cell(row["store_name"]),
                        escape_csv_cell(row["product_id"]),
                        escape_csv_cell(row["product_name"]),
                        escape_csv_cell(row["category"]),
                        escape_csv_cell(row["stock_on_hand"]),
                        escape_csv_cell(row["stock_in_transit"]),
                        escape_csv_cell(row["reorder_point"]),
                        escape_csv_cell(f"{row['avg_daily_units']:.2f}"),
                        escape_csv_cell(cover_str),
                        escape_csv_cell(row["status"]),
                    ]
                )
    except DatabaseUnavailableError:
        writer.writerow(["Database unavailable. Try exporting again shortly."])

    output.seek(0)
    headers = {"Content-Disposition": 'attachment; filename="inventory_health_export.csv"'}
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv; charset=utf-8", headers=headers)

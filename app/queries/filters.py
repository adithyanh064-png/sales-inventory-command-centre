"""Shared filter parsing, URL query building, and pure metric helpers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from urllib.parse import urlencode

from sqlalchemy import text
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class DashboardFilters:
    start_date: date | None = None
    end_date: date | None = None
    region: str = ""
    store_id: str = ""
    category: str = ""

    def to_query_string(self, extra: dict[str, str | int] | None = None) -> str:
        """Build a clean query string preserving active filters."""
        params: dict[str, str] = {}
        if self.start_date:
            params["start_date"] = self.start_date.isoformat()
        if self.end_date:
            params["end_date"] = self.end_date.isoformat()
        if self.region:
            params["region"] = self.region
        if self.store_id:
            params["store_id"] = self.store_id
        if self.category:
            params["category"] = self.category
        if extra:
            for k, v in extra.items():
                if v is not None and str(v) != "":
                    params[k] = str(v)
        return urlencode(params)

    @property
    def has_active_filters(self) -> bool:
        return bool(self.start_date or self.end_date or self.region or self.store_id or self.category)


@dataclass(frozen=True)
class FilterOptions:
    regions: list[str]
    stores: list[dict[str, str]]
    categories: list[str]
    min_date: date | None
    max_date: date | None
    has_data: bool


def parse_filters(
    start_date: str | None = None,
    end_date: str | None = None,
    region: str | None = None,
    store_id: str | None = None,
    category: str | None = None,
) -> DashboardFilters:
    """Safely parse URL query parameters into DashboardFilters."""
    parsed_start: date | None = None
    parsed_end: date | None = None
    if start_date:
        try:
            parsed_start = date.fromisoformat(start_date.strip())
        except ValueError:
            parsed_start = None
    if end_date:
        try:
            parsed_end = date.fromisoformat(end_date.strip())
        except ValueError:
            parsed_end = None
    if parsed_start and parsed_end and parsed_start > parsed_end:
        parsed_start, parsed_end = parsed_end, parsed_start

    return DashboardFilters(
        start_date=parsed_start,
        end_date=parsed_end,
        region=(region or "").strip(),
        store_id=(store_id or "").strip(),
        category=(category or "").strip(),
    )


def latest_complete_month_pair(today: date) -> tuple[date, date]:
    """Return (latest_complete_month_start, previous_month_start) given dashboard 'today'."""
    is_month_end = (today + timedelta(days=1)).month != today.month
    if is_month_end:
        latest_complete = today.replace(day=1)
    else:
        latest_complete = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
    previous_month = (latest_complete - timedelta(days=1)).replace(day=1)
    return latest_complete, previous_month


def build_sales_where(filters: DashboardFilters, params: dict[str, object]) -> str:
    """Build parameterised WHERE clause fragments for fact_sales + dim_store + dim_product."""
    clauses: list[str] = []
    if filters.start_date:
        clauses.append("fs.sale_date >= :start_date")
        params["start_date"] = filters.start_date
    if filters.end_date:
        clauses.append("fs.sale_date <= :end_date")
        params["end_date"] = filters.end_date
    if filters.region:
        clauses.append("ds.region = :region")
        params["region"] = filters.region
    if filters.store_id:
        clauses.append("fs.store_id = :store_id")
        params["store_id"] = filters.store_id
    if filters.category:
        clauses.append("dp.category = :category")
        params["category"] = filters.category
    return ("WHERE " + " AND ".join(clauses)) if clauses else ""


def build_dimension_where(filters: DashboardFilters, params: dict[str, object]) -> str:
    """Build parameterised WHERE clause for region/store/category (ignoring date range)."""
    clauses: list[str] = []
    if filters.region:
        clauses.append("ds.region = :region")
        params["region"] = filters.region
    if filters.store_id:
        clauses.append("ds.store_id = :store_id")
        params["store_id"] = filters.store_id
    if filters.category:
        clauses.append("dp.category = :category")
        params["category"] = filters.category
    return ("WHERE " + " AND ".join(clauses)) if clauses else ""


def get_filter_options(session: Session) -> FilterOptions:
    """Fetch dropdown options and data availability metadata."""
    regions = [
        r[0]
        for r in session.execute(
            text("SELECT DISTINCT region FROM dim_store ORDER BY region")
        ).fetchall()
    ]
    stores = [
        {"store_id": r[0], "store_name": r[1], "region": r[2], "city": r[3]}
        for r in session.execute(
            text("SELECT store_id, store_name, region, city FROM dim_store ORDER BY store_name")
        ).fetchall()
    ]
    categories = [
        r[0]
        for r in session.execute(
            text("SELECT DISTINCT category FROM dim_product ORDER BY category")
        ).fetchall()
    ]
    bounds = session.execute(
        text("SELECT MIN(sale_date), MAX(sale_date) FROM fact_sales")
    ).fetchone()
    min_date = bounds[0] if bounds else None
    max_date = bounds[1] if bounds else None

    has_inv = (
        session.execute(text("SELECT 1 FROM fact_inventory_snapshot LIMIT 1")).fetchone() is not None
    )
    return FilterOptions(
        regions=regions,
        stores=stores,
        categories=categories,
        min_date=min_date,
        max_date=max_date,
        has_data=(max_date is not None or has_inv),
    )

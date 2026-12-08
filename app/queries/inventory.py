"""SQL queries and pure classification helpers for the Inventory page."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import (
    AVG_DAILY_UNITS_WINDOW_DAYS,
    OVERSTOCK_COVER_DAYS,
    STOCKOUT_RISK_DAYS,
)
from app.queries.filters import DashboardFilters, build_dimension_where

# Explicit allow-list for ORDER BY columns (Rules.md)
INVENTORY_SORT_ALLOWLIST: dict[str, str] = {
    "stock_on_hand": "stock_on_hand",
    "stock_cover": "stock_cover_sort",
    "avg_daily_units": "avg_daily_units",
    "reorder_point": "reorder_point",
    "product_name": "product_name",
    "store_name": "store_name",
    "status": "status_priority",
}


def classify_inventory_item(
    *,
    stock_on_hand: int,
    stock_in_transit: int,
    reorder_point: int,
    units_28d: int,
) -> dict[str, object]:
    """Compute PRD inventory metrics and status label for one store-product row."""
    avg_daily_units = units_28d / float(AVG_DAILY_UNITS_WINDOW_DAYS)
    if avg_daily_units > 0:
        stock_cover_days: float | None = stock_on_hand / avg_daily_units
        effective_cover_days: float | None = (stock_on_hand + stock_in_transit) / avg_daily_units
        is_stockout_risk = effective_cover_days < STOCKOUT_RISK_DAYS
        is_overstock = stock_cover_days > OVERSTOCK_COVER_DAYS
    else:
        stock_cover_days = None
        is_stockout_risk = False
        is_overstock = stock_on_hand > 0

    is_low_stock = stock_on_hand < reorder_point

    if stock_on_hand == 0:
        status = "Out of stock"
        status_tone = "danger"
        status_priority = 1
    elif is_stockout_risk:
        status = "Stockout risk"
        status_tone = "danger"
        status_priority = 2
    elif is_low_stock:
        status = "Low stock"
        status_tone = "warning"
        status_priority = 3
    elif is_overstock:
        status = "Overstock"
        status_tone = "warning"
        status_priority = 4
    else:
        status = "Healthy"
        status_tone = "neutral"
        status_priority = 5

    return {
        "avg_daily_units": avg_daily_units,
        "stock_cover_days": stock_cover_days,
        "is_stockout_risk": is_stockout_risk,
        "is_low_stock": is_low_stock,
        "is_overstock": is_overstock,
        "status": status,
        "status_tone": status_tone,
        "status_priority": status_priority,
    }


@dataclass
class InventoryPageData:
    today: date | None
    latest_snapshot_date: date | None
    total_items: int
    out_of_stock_count: int
    stockout_risk_count: int
    low_stock_count: int
    overstock_count: int
    table_rows: list[dict[str, object]]
    total_matching_rows: int
    page: int
    page_size: int
    total_pages: int
    stock_by_region_category: list[dict[str, object]]
    overstock_items: list[dict[str, object]]


def _fetch_enriched_inventory(
    session: Session,
    filters: DashboardFilters,
) -> tuple[date | None, date | None, list[dict[str, object]]]:
    """Fetch v_latest_inventory joined with 28-day sales velocity."""
    today_row = session.execute(text("SELECT MAX(sale_date) FROM fact_sales")).fetchone()
    today: date | None = today_row[0] if today_row else None

    snap_row = session.execute(text("SELECT MAX(snapshot_date) FROM v_latest_inventory")).fetchone()
    latest_snapshot: date | None = snap_row[0] if snap_row else None

    anchor_date = today or latest_snapshot or date.today()
    window_start = anchor_date - timedelta(days=AVG_DAILY_UNITS_WINDOW_DAYS - 1)

    params: dict[str, object] = {
        "window_start": window_start,
        "anchor_date": anchor_date,
    }
    dim_where = build_dimension_where(filters, params)

    rows = session.execute(
        text(
            f"""
            WITH recent_sales AS (
                SELECT
                    fs.store_id,
                    fs.product_id,
                    COALESCE(SUM(fs.quantity), 0) AS units_28d
                FROM fact_sales fs
                WHERE fs.sale_date >= :window_start AND fs.sale_date <= :anchor_date
                GROUP BY fs.store_id, fs.product_id
            )
            SELECT
                vi.snapshot_date,
                ds.store_id,
                ds.store_name,
                ds.city,
                ds.region,
                dp.product_id,
                dp.product_name,
                dp.category,
                dp.unit_cost,
                dp.reorder_point,
                vi.stock_on_hand,
                vi.stock_in_transit,
                COALESCE(rs.units_28d, 0) AS units_28d
            FROM v_latest_inventory vi
            JOIN dim_store ds ON ds.store_id = vi.store_id
            JOIN dim_product dp ON dp.product_id = vi.product_id
            LEFT JOIN recent_sales rs
                ON rs.store_id = vi.store_id AND rs.product_id = vi.product_id
            {dim_where}
            """
        ),
        params,
    ).fetchall()

    enriched: list[dict[str, object]] = []
    for r in rows:
        on_hand = int(r[10])
        in_transit = int(r[11])
        reorder_pt = int(r[9])
        units_28d = int(r[12])
        metrics = classify_inventory_item(
            stock_on_hand=on_hand,
            stock_in_transit=in_transit,
            reorder_point=reorder_pt,
            units_28d=units_28d,
        )
        cover = metrics["stock_cover_days"]
        enriched.append(
            {
                "snapshot_date": r[0],
                "store_id": r[1],
                "store_name": r[2],
                "city": r[3],
                "region": r[4],
                "product_id": r[5],
                "product_name": r[6],
                "category": r[7],
                "unit_cost": float(r[8]),
                "stock_value": on_hand * float(r[8]),
                "reorder_point": reorder_pt,
                "stock_on_hand": on_hand,
                "stock_in_transit": in_transit,
                "units_28d": units_28d,
                "stock_cover_sort": cover if cover is not None else 999999.0,
                **metrics,
            }
        )

    return today, latest_snapshot, enriched


def get_inventory_page_data(
    session: Session,
    filters: DashboardFilters,
    *,
    search: str = "",
    sort_by: str = "status",
    sort_dir: str = "asc",
    scope: str = "attention",  # attention (low stock + stockout risk) | all | overstock
    page: int = 1,
    page_size: int = 20,
    for_export: bool = False,
) -> InventoryPageData:
    """Return sorted, filtered, paginated inventory items plus region/category summary and overstock list."""
    today, latest_snapshot, all_items = _fetch_enriched_inventory(session, filters)

    out_of_stock_count = sum(1 for item in all_items if item["status"] == "Out of stock")
    stockout_risk_count = sum(1 for item in all_items if item["is_stockout_risk"])
    low_stock_count = sum(1 for item in all_items if item["is_low_stock"])
    overstock_count = sum(1 for item in all_items if item["is_overstock"])

    # Filter scope for main table
    if scope == "all":
        filtered = list(all_items)
    elif scope == "overstock":
        filtered = [item for item in all_items if item["is_overstock"]]
    else:
        filtered = [
            item for item in all_items if item["is_low_stock"] or item["is_stockout_risk"]
        ]

    # Search filter
    q = search.strip().lower()
    if q:
        filtered = [
            item
            for item in filtered
            if q in str(item["product_id"]).lower()
            or q in str(item["product_name"]).lower()
            or q in str(item["store_id"]).lower()
            or q in str(item["store_name"]).lower()
            or q in str(item["city"]).lower()
        ]

    # Allow-listed sort column
    safe_col = INVENTORY_SORT_ALLOWLIST.get(sort_by, "status_priority")
    reverse = sort_dir.lower() == "desc"
    filtered.sort(
        key=lambda item: (
            item[safe_col],
            str(item["store_name"]),
            str(item["product_name"]),
        ),
        reverse=reverse,
    )

    total_matching = len(filtered)
    total_pages = max(1, (total_matching + page_size - 1) // page_size)
    safe_page = max(1, min(page, total_pages))

    if for_export:
        table_rows = filtered
    else:
        start_idx = (safe_page - 1) * page_size
        table_rows = filtered[start_idx : start_idx + page_size]

    # Stock by region and category
    reg_cat_map: dict[tuple[str, str], dict[str, object]] = {}
    for item in all_items:
        key = (str(item["region"]), str(item["category"]))
        if key not in reg_cat_map:
            reg_cat_map[key] = {
                "region": key[0],
                "category": key[1],
                "stock_on_hand": 0,
                "stock_in_transit": 0,
                "stock_value": 0.0,
                "low_stock_items": 0,
            }
        bucket = reg_cat_map[key]
        bucket["stock_on_hand"] = int(bucket["stock_on_hand"]) + int(item["stock_on_hand"])
        bucket["stock_in_transit"] = int(bucket["stock_in_transit"]) + int(item["stock_in_transit"])
        bucket["stock_value"] = float(bucket["stock_value"]) + float(item["stock_value"])
        if item["is_low_stock"]:
            bucket["low_stock_items"] = int(bucket["low_stock_items"]) + 1

    stock_by_region_category = sorted(
        reg_cat_map.values(),
        key=lambda r: (str(r["region"]), str(r["category"])),
    )

    # Overstocked slow movers (top 15 by stock value)
    overstock_items = sorted(
        [item for item in all_items if item["is_overstock"]],
        key=lambda item: (float(item["stock_value"]), int(item["stock_on_hand"])),
        reverse=True,
    )[:15]

    return InventoryPageData(
        today=today,
        latest_snapshot_date=latest_snapshot,
        total_items=len(all_items),
        out_of_stock_count=out_of_stock_count,
        stockout_risk_count=stockout_risk_count,
        low_stock_count=low_stock_count,
        overstock_count=overstock_count,
        table_rows=table_rows,
        total_matching_rows=total_matching,
        page=safe_page,
        page_size=page_size,
        total_pages=total_pages,
        stock_by_region_category=stock_by_region_category,
        overstock_items=overstock_items,
    )

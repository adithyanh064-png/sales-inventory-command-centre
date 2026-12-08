"""SQL queries for the Overview page."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.queries.filters import (
    DashboardFilters,
    build_dimension_where,
    build_sales_where,
    latest_complete_month_pair,
)


@dataclass
class OverviewData:
    today: date | None
    total_sales: float
    gross_margin_amount: float
    gross_margin_pct: float
    mom_growth_pct: float | None
    latest_month_label: str
    prev_month_label: str
    latest_month_sales: float
    prev_month_sales: float
    stock_on_hand_units: int
    stock_on_hand_value: float
    low_stock_count: int
    latest_snapshot_date: date | None
    monthly_trend: list[dict[str, object]]
    sales_by_region: list[dict[str, object]]
    top_products: list[dict[str, object]]
    has_sales_match: bool


def _add_month(d: date) -> date:
    if d.month == 12:
        return date(d.year + 1, 1, 1)
    return date(d.year, d.month + 1, 1)


def get_overview_data(session: Session, filters: DashboardFilters) -> OverviewData:
    """Compute all KPIs, trend series, region breakdown, and top products for Overview."""
    today_row = session.execute(text("SELECT MAX(sale_date) FROM fact_sales")).fetchone()
    today: date | None = today_row[0] if today_row else None

    sales_params: dict[str, object] = {}
    sales_where = build_sales_where(filters, sales_params)

    kpi_row = session.execute(
        text(
            f"""
            SELECT
                COALESCE(SUM(fs.revenue), 0) AS total_sales,
                COALESCE(SUM(fs.revenue - (fs.quantity * dp.unit_cost)), 0) AS gross_margin,
                COUNT(fs.transaction_id) AS txn_count
            FROM fact_sales fs
            JOIN dim_store ds ON ds.store_id = fs.store_id
            JOIN dim_product dp ON dp.product_id = fs.product_id
            {sales_where}
            """
        ),
        sales_params,
    ).fetchone()

    total_sales = float(kpi_row[0]) if kpi_row else 0.0
    gross_margin_amount = float(kpi_row[1]) if kpi_row else 0.0
    txn_count = int(kpi_row[2]) if kpi_row else 0
    gross_margin_pct = (gross_margin_amount / total_sales * 100.0) if total_sales > 0 else 0.0

    # Month-on-month growth: latest complete month vs month before (ignoring date-range filter,
    # applying region/store/category filters so the comparison remains valid).
    mom_growth_pct: float | None = None
    latest_month_label = "—"
    prev_month_label = "—"
    latest_month_sales = 0.0
    prev_month_sales = 0.0

    if today is not None:
        latest_m, prev_m = latest_complete_month_pair(today)
        latest_month_label = latest_m.strftime("%b %Y")
        prev_month_label = prev_m.strftime("%b %Y")
        latest_end = _add_month(latest_m) - timedelta(days=1)

        mom_params: dict[str, object] = {
            "prev_m": prev_m,
            "latest_m": latest_m,
            "latest_end": latest_end,
        }
        dim_where = build_dimension_where(filters, mom_params)
        dim_extra = ("AND " + dim_where[len("WHERE ") :]) if dim_where else ""

        mom_rows = session.execute(
            text(
                f"""
                SELECT
                    DATE_TRUNC('month', fs.sale_date)::date AS m,
                    COALESCE(SUM(fs.revenue), 0) AS rev
                FROM fact_sales fs
                JOIN dim_store ds ON ds.store_id = fs.store_id
                JOIN dim_product dp ON dp.product_id = fs.product_id
                WHERE fs.sale_date >= :prev_m AND fs.sale_date <= :latest_end
                {dim_extra}
                GROUP BY 1
                """
            ),
            mom_params,
        ).fetchall()
        month_totals = {r[0]: float(r[1]) for r in mom_rows}
        latest_month_sales = month_totals.get(latest_m, 0.0)
        prev_month_sales = month_totals.get(prev_m, 0.0)
        if prev_month_sales > 0:
            mom_growth_pct = ((latest_month_sales - prev_month_sales) / prev_month_sales) * 100.0

    # Stock KPIs from v_latest_inventory (never summed across dates; date filter ignored per PRD)
    inv_params: dict[str, object] = {}
    inv_where = build_dimension_where(filters, inv_params)
    inv_row = session.execute(
        text(
            f"""
            SELECT
                COALESCE(SUM(vi.stock_on_hand), 0) AS stock_units,
                COALESCE(SUM(vi.stock_on_hand * dp.unit_cost), 0) AS stock_value,
                COALESCE(SUM(CASE WHEN vi.stock_on_hand < dp.reorder_point THEN 1 ELSE 0 END), 0) AS low_stock_cnt,
                MAX(vi.snapshot_date) AS latest_snap
            FROM v_latest_inventory vi
            JOIN dim_store ds ON ds.store_id = vi.store_id
            JOIN dim_product dp ON dp.product_id = vi.product_id
            {inv_where}
            """
        ),
        inv_params,
    ).fetchone()

    stock_on_hand_units = int(inv_row[0]) if inv_row else 0
    stock_on_hand_value = float(inv_row[1]) if inv_row else 0.0
    low_stock_count = int(inv_row[2]) if inv_row else 0
    latest_snapshot_date = inv_row[3] if inv_row else None

    # Monthly trend + targets
    trend_rows = session.execute(
        text(
            f"""
            SELECT
                dd.year_month,
                MIN(dd.date_key) AS month_start,
                COALESCE(SUM(fs.revenue), 0) AS revenue,
                COALESCE(SUM(fs.quantity), 0) AS units
            FROM fact_sales fs
            JOIN dim_date dd ON dd.date_key = fs.sale_date
            JOIN dim_store ds ON ds.store_id = fs.store_id
            JOIN dim_product dp ON dp.product_id = fs.product_id
            {sales_where}
            GROUP BY dd.year_month
            ORDER BY dd.year_month
            """
        ),
        sales_params,
    ).fetchall()

    # Regional targets per month (filtered by region & date range if provided)
    target_params: dict[str, object] = {}
    target_clauses: list[str] = []
    if filters.region:
        target_clauses.append("region = :region")
        target_params["region"] = filters.region
    if filters.start_date:
        target_clauses.append("month >= :t_start")
        target_params["t_start"] = filters.start_date.replace(day=1)
    if filters.end_date:
        target_clauses.append("month <= :t_end")
        target_params["t_end"] = filters.end_date.replace(day=1)
    target_where = ("WHERE " + " AND ".join(target_clauses)) if target_clauses else ""

    target_rows = session.execute(
        text(
            f"""
            SELECT TO_CHAR(month, 'YYYY-MM') AS ym, COALESCE(SUM(target_sales), 0) AS target_sales
            FROM sales_target
            {target_where}
            GROUP BY 1
            """
        ),
        target_params,
    ).fetchall()
    target_by_ym = {r[0]: float(r[1]) for r in target_rows}

    monthly_trend = [
        {
            "year_month": r[0],
            "label": r[1].strftime("%b %Y"),
            "revenue": float(r[2]),
            "units": int(r[3]),
            "target": target_by_ym.get(r[0], 0.0) if (not filters.store_id and not filters.category) else None,
        }
        for r in trend_rows
    ]

    # Sales by region
    reg_rows = session.execute(
        text(
            f"""
            SELECT
                ds.region,
                COALESCE(SUM(fs.revenue), 0) AS revenue,
                COALESCE(SUM(fs.revenue - (fs.quantity * dp.unit_cost)), 0) AS margin,
                COALESCE(SUM(fs.quantity), 0) AS units
            FROM fact_sales fs
            JOIN dim_store ds ON ds.store_id = fs.store_id
            JOIN dim_product dp ON dp.product_id = fs.product_id
            {sales_where}
            GROUP BY ds.region
            ORDER BY revenue DESC
            """
        ),
        sales_params,
    ).fetchall()
    sales_by_region = [
        {
            "region": r[0],
            "revenue": float(r[1]),
            "margin": float(r[2]),
            "units": int(r[3]),
            "share_pct": (float(r[1]) / total_sales * 100.0) if total_sales > 0 else 0.0,
        }
        for r in reg_rows
    ]

    # Top 5 products
    prod_rows = session.execute(
        text(
            f"""
            SELECT
                dp.product_id,
                dp.product_name,
                dp.category,
                COALESCE(SUM(fs.quantity), 0) AS units,
                COALESCE(SUM(fs.revenue), 0) AS revenue,
                COALESCE(SUM(fs.revenue - (fs.quantity * dp.unit_cost)), 0) AS margin
            FROM fact_sales fs
            JOIN dim_store ds ON ds.store_id = fs.store_id
            JOIN dim_product dp ON dp.product_id = fs.product_id
            {sales_where}
            GROUP BY dp.product_id, dp.product_name, dp.category
            ORDER BY revenue DESC
            LIMIT 5
            """
        ),
        sales_params,
    ).fetchall()
    top_products = [
        {
            "product_id": r[0],
            "product_name": r[1],
            "category": r[2],
            "units": int(r[3]),
            "revenue": float(r[4]),
            "margin_pct": (float(r[5]) / float(r[4]) * 100.0) if float(r[4]) > 0 else 0.0,
        }
        for r in prod_rows
    ]

    return OverviewData(
        today=today,
        total_sales=total_sales,
        gross_margin_amount=gross_margin_amount,
        gross_margin_pct=gross_margin_pct,
        mom_growth_pct=mom_growth_pct,
        latest_month_label=latest_month_label,
        prev_month_label=prev_month_label,
        latest_month_sales=latest_month_sales,
        prev_month_sales=prev_month_sales,
        stock_on_hand_units=stock_on_hand_units,
        stock_on_hand_value=stock_on_hand_value,
        low_stock_count=low_stock_count,
        latest_snapshot_date=latest_snapshot_date,
        monthly_trend=monthly_trend,
        sales_by_region=sales_by_region,
        top_products=top_products,
        has_sales_match=txn_count > 0,
    )

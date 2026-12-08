"""SQL queries for the Regions page."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.queries.filters import DashboardFilters, build_sales_where


@dataclass
class RegionsData:
    sales_vs_target: list[dict[str, object]]
    top_stores: list[dict[str, object]]
    bottom_stores: list[dict[str, object]]
    category_performance: list[dict[str, object]]
    monthly_labels: list[str]
    monthly_series: dict[str, list[float]]
    monthly_rows: list[dict[str, object]]
    has_matches: bool
    target_note: str | None


def get_regions_data(session: Session, filters: DashboardFilters) -> RegionsData:
    """Fetch regional target attainment, store rankings, category mix, and monthly trend."""
    sales_params: dict[str, object] = {}
    sales_where = build_sales_where(filters, sales_params)

    # Actual sales by region
    actual_rows = session.execute(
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
            """
        ),
        sales_params,
    ).fetchall()
    actual_map = {
        r[0]: {
            "revenue": float(r[1]),
            "margin": float(r[2]),
            "units": int(r[3]),
        }
        for r in actual_rows
    }

    # Targets by region (matching date range months and region filter)
    t_params: dict[str, object] = {}
    t_clauses: list[str] = []
    if filters.region:
        t_clauses.append("region = :region")
        t_params["region"] = filters.region
    if filters.start_date:
        t_clauses.append("month >= :t_start")
        t_params["t_start"] = filters.start_date.replace(day=1)
    if filters.end_date:
        t_clauses.append("month <= :t_end")
        t_params["t_end"] = filters.end_date.replace(day=1)
    t_where = ("WHERE " + " AND ".join(t_clauses)) if t_clauses else ""

    target_rows = session.execute(
        text(
            f"""
            SELECT region, COALESCE(SUM(target_sales), 0) AS target_sales
            FROM sales_target
            {t_where}
            GROUP BY region
            ORDER BY region
            """
        ),
        t_params,
    ).fetchall()
    target_map = {r[0]: float(r[1]) for r in target_rows}

    all_regions = sorted(set(actual_map.keys()) | set(target_map.keys()))
    sales_vs_target: list[dict[str, object]] = []
    for reg in all_regions:
        act = actual_map.get(reg, {"revenue": 0.0, "margin": 0.0, "units": 0})
        tgt = target_map.get(reg, 0.0)
        rev = float(act["revenue"])
        attainment = (rev / tgt * 100.0) if tgt > 0 else None
        sales_vs_target.append(
            {
                "region": reg,
                "revenue": rev,
                "target": tgt,
                "variance": rev - tgt,
                "attainment_pct": attainment,
                "margin": float(act["margin"]),
                "units": int(act["units"]),
            }
        )
    sales_vs_target.sort(key=lambda r: float(r["revenue"]), reverse=True)

    target_note = None
    if filters.store_id or filters.category:
        target_note = "Targets are set at region and month level; store and category filters narrow actual sales only."

    # Store performance (top 5 and bottom 5)
    store_rows = session.execute(
        text(
            f"""
            SELECT
                ds.store_id,
                ds.store_name,
                ds.city,
                ds.region,
                COALESCE(SUM(fs.revenue), 0) AS revenue,
                COALESCE(SUM(fs.quantity), 0) AS units,
                COALESCE(SUM(fs.revenue - (fs.quantity * dp.unit_cost)), 0) AS margin
            FROM fact_sales fs
            JOIN dim_store ds ON ds.store_id = fs.store_id
            JOIN dim_product dp ON dp.product_id = fs.product_id
            {sales_where}
            GROUP BY ds.store_id, ds.store_name, ds.city, ds.region
            ORDER BY revenue DESC
            """
        ),
        sales_params,
    ).fetchall()

    store_list = [
        {
            "store_id": r[0],
            "store_name": r[1],
            "city": r[2],
            "region": r[3],
            "revenue": float(r[4]),
            "units": int(r[5]),
            "margin_pct": (float(r[6]) / float(r[4]) * 100.0) if float(r[4]) > 0 else 0.0,
        }
        for r in store_rows
    ]
    top_stores = store_list[:5]
    bottom_stores = list(reversed(store_list[-5:])) if len(store_list) > 5 else list(reversed(store_list))

    # Category performance
    cat_rows = session.execute(
        text(
            f"""
            SELECT
                dp.category,
                COALESCE(SUM(fs.revenue), 0) AS revenue,
                COALESCE(SUM(fs.quantity), 0) AS units,
                COALESCE(SUM(fs.revenue - (fs.quantity * dp.unit_cost)), 0) AS margin
            FROM fact_sales fs
            JOIN dim_store ds ON ds.store_id = fs.store_id
            JOIN dim_product dp ON dp.product_id = fs.product_id
            {sales_where}
            GROUP BY dp.category
            ORDER BY revenue DESC
            """
        ),
        sales_params,
    ).fetchall()
    total_rev = sum(float(r[1]) for r in cat_rows)
    category_performance = [
        {
            "category": r[0],
            "revenue": float(r[1]),
            "units": int(r[2]),
            "margin": float(r[3]),
            "margin_pct": (float(r[3]) / float(r[1]) * 100.0) if float(r[1]) > 0 else 0.0,
            "share_pct": (float(r[1]) / total_rev * 100.0) if total_rev > 0 else 0.0,
        }
        for r in cat_rows
    ]

    # Monthly regional trend
    trend_rows = session.execute(
        text(
            f"""
            SELECT
                dd.year_month,
                MIN(dd.date_key) AS month_start,
                ds.region,
                COALESCE(SUM(fs.revenue), 0) AS revenue
            FROM fact_sales fs
            JOIN dim_date dd ON dd.date_key = fs.sale_date
            JOIN dim_store ds ON ds.store_id = fs.store_id
            JOIN dim_product dp ON dp.product_id = fs.product_id
            {sales_where}
            GROUP BY dd.year_month, ds.region
            ORDER BY dd.year_month, ds.region
            """
        ),
        sales_params,
    ).fetchall()

    month_labels_map: dict[str, str] = {}
    region_month_rev: dict[tuple[str, str], float] = {}
    trend_regions: set[str] = set()
    for r in trend_rows:
        ym = str(r[0])
        month_labels_map[ym] = r[1].strftime("%b %Y")
        reg = str(r[2])
        trend_regions.add(reg)
        region_month_rev[(ym, reg)] = float(r[3])

    ordered_yms = sorted(month_labels_map.keys())
    monthly_labels = [month_labels_map[ym] for ym in ordered_yms]
    ordered_regions = sorted(trend_regions)
    monthly_series = {
        reg: [region_month_rev.get((ym, reg), 0.0) for ym in ordered_yms]
        for reg in ordered_regions
    }
    monthly_rows = [
        {
            "year_month": ym,
            "label": month_labels_map[ym],
            "by_region": {reg: region_month_rev.get((ym, reg), 0.0) for reg in ordered_regions},
        }
        for ym in ordered_yms
    ]

    return RegionsData(
        sales_vs_target=sales_vs_target,
        top_stores=top_stores,
        bottom_stores=bottom_stores,
        category_performance=category_performance,
        monthly_labels=monthly_labels,
        monthly_series=monthly_series,
        monthly_rows=monthly_rows,
        has_matches=len(store_list) > 0,
        target_note=target_note,
    )

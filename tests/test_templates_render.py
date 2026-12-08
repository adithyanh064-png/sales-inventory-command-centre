"""Verify all Jinja2 templates render cleanly across populated, empty, and error states."""

from __future__ import annotations

from datetime import date, datetime, timezone

from starlette.requests import Request

from app.pipeline.load import PipelineSummary
from app.pipeline.validate import ValidationIssue
from app.queries.filters import DashboardFilters, FilterOptions
from app.queries.inventory import InventoryPageData, classify_inventory_item
from app.queries.overview import OverviewData
from app.queries.quality import DataQualityData
from app.queries.regions import RegionsData
from app.templating import templates


def _fake_request(path: str = "/") -> Request:
    scope = {
        "type": "http",
        "method": "GET",
        "path": path,
        "headers": [],
        "query_string": b"",
    }
    return Request(scope)


def _sample_options(has_data: bool = True) -> FilterOptions:
    return FilterOptions(
        regions=["North", "South", "East", "West"],
        stores=[{"store_id": "STR-01", "store_name": "New Delhi Connaught Place Outer Circle Hub", "region": "North", "city": "New Delhi"}],
        categories=["Carbonated Soft Drinks", "Cold Brew & Iced Coffee"],
        min_date=date(2025, 12, 1),
        max_date=date(2026, 11, 30),
        has_data=has_data,
    )


def test_overview_template_renders_populated_and_empty() -> None:
    req = _fake_request("/")
    filters = DashboardFilters()

    ov_data = OverviewData(
        today=date(2026, 11, 30),
        total_sales=12500000.0,
        gross_margin_amount=4750000.0,
        gross_margin_pct=38.0,
        mom_growth_pct=6.4,
        latest_month_label="Nov 2026",
        prev_month_label="Oct 2026",
        latest_month_sales=1400000.0,
        prev_month_sales=1315789.0,
        stock_on_hand_units=142000,
        stock_on_hand_value=5200000.0,
        low_stock_count=18,
        latest_snapshot_date=date(2026, 11, 30),
        monthly_trend=[
            {"year_month": "2026-10", "label": "Oct 2026", "revenue": 1315789.0, "units": 24000, "target": 1300000.0},
            {"year_month": "2026-11", "label": "Nov 2026", "revenue": 1400000.0, "units": 25500, "target": 1350000.0},
        ],
        sales_by_region=[
            {"region": "West", "revenue": 4200000.0, "margin": 1600000.0, "units": 80000, "share_pct": 33.6},
        ],
        top_products=[
            {
                "product_id": "PRD-013",
                "product_name": "Deccan Craft Cold Brew Arabica & Roasted Chicory Zero Sugar 330 ml",
                "category": "Cold Brew & Iced Coffee",
                "units": 12400,
                "revenue": 1180000.0,
                "margin_pct": 42.5,
            }
        ],
        has_sales_match=True,
    )

    html = templates.get_template("pages/overview.html").render(
        request=req,
        active_nav="overview",
        page_title="Sales & inventory overview",
        filters=filters,
        db_error=None,
        filter_options=_sample_options(True),
        data=ov_data,
    )
    assert "Deccan Craft Cold Brew" in html
    assert "INR 1.25 Cr" in html
    assert "All data is synthetic." in html

    empty_html = templates.get_template("pages/overview.html").render(
        request=req,
        active_nav="overview",
        page_title="Sales & inventory overview",
        filters=filters,
        db_error=None,
        filter_options=_sample_options(False),
        data=ov_data,
    )
    assert "No sales or inventory data loaded" in empty_html


def test_inventory_regions_upload_and_quality_templates_render() -> None:
    filters = DashboardFilters()
    metrics = classify_inventory_item(stock_on_hand=10, stock_in_transit=5, reorder_point=40, units_28d=84)
    inv_row = {
        "snapshot_date": date(2026, 11, 30),
        "store_id": "STR-06",
        "store_name": "Bengaluru Indiranagar 100 Feet Road Flagship Outlet",
        "city": "Bengaluru",
        "region": "South",
        "product_id": "PRD-001",
        "product_name": "Nimbu Fizz Classic Lime Sparkle 300 ml",
        "category": "Carbonated Soft Drinks",
        "unit_cost": 25.0,
        "stock_value": 250.0,
        "reorder_point": 40,
        "stock_on_hand": 10,
        "stock_in_transit": 5,
        "units_28d": 84,
        "stock_cover_sort": 3.33,
        **metrics,
    }
    inv_data = InventoryPageData(
        today=date(2026, 11, 30),
        latest_snapshot_date=date(2026, 11, 30),
        total_items=1200,
        out_of_stock_count=2,
        stockout_risk_count=6,
        low_stock_count=14,
        overstock_count=22,
        table_rows=[inv_row],
        total_matching_rows=1,
        page=1,
        page_size=20,
        total_pages=1,
        stock_by_region_category=[
            {"region": "South", "category": "Carbonated Soft Drinks", "stock_on_hand": 5000, "stock_in_transit": 300, "stock_value": 125000.0, "low_stock_items": 3}
        ],
        overstock_items=[inv_row],
    )
    inv_html = templates.get_template("pages/inventory.html").render(
        request=_fake_request("/inventory"),
        active_nav="inventory",
        page_title="Inventory health",
        filters=filters,
        q="",
        sort_by="status",
        sort_dir="asc",
        scope="attention",
        db_error=None,
        filter_options=_sample_options(True),
        data=inv_data,
    )
    assert "Bengaluru Indiranagar" in inv_html
    assert "Export CSV" in inv_html

    reg_data = RegionsData(
        sales_vs_target=[
            {"region": "West", "revenue": 4200000.0, "target": 4000000.0, "variance": 200000.0, "attainment_pct": 105.0, "margin": 1600000.0, "units": 80000}
        ],
        top_stores=[
            {"store_id": "STR-16", "store_name": "Mumbai Lower Parel High Street Beverage Depot", "city": "Mumbai", "region": "West", "revenue": 950000.0, "units": 18000, "margin_pct": 39.2}
        ],
        bottom_stores=[
            {"store_id": "STR-14", "store_name": "Patna Boring Road Market Hub", "city": "Patna", "region": "East", "revenue": 320000.0, "units": 6500, "margin_pct": 36.5}
        ],
        category_performance=[
            {"category": "Carbonated Soft Drinks", "revenue": 3100000.0, "units": 75000, "margin": 1150000.0, "margin_pct": 37.1, "share_pct": 35.0}
        ],
        monthly_labels=["Nov 2026"],
        monthly_series={"West": [420000.0]},
        monthly_rows=[{"year_month": "2026-11", "label": "Nov 2026", "by_region": {"West": 420000.0}}],
        has_matches=True,
        target_note=None,
    )
    reg_html = templates.get_template("pages/regions.html").render(
        request=_fake_request("/regions"),
        active_nav="regions",
        page_title="Regional performance",
        filters=filters,
        db_error=None,
        filter_options=_sample_options(True),
        data=reg_data,
    )
    assert "Mumbai Lower Parel" in reg_html
    assert "105.0%" in reg_html

    upload_summary = PipelineSummary(
        run_id="11111111-1111-1111-1111-111111111111",
        file_type="sales",
        source_label="sample_sales_with_errors.csv",
        status="CHECK_PASSED",
        rows_read=20,
        rows_loaded=17,
        rows_skipped=0,
        rows_rejected=3,
        runtime_ms=14,
        issues=[
            ValidationIssue("sample_sales_with_errors.csv", 18, {"store_id": "STR-999"}, "UNKNOWN_STORE", "Unknown store")
        ],
        rule_counts={"UNKNOWN_STORE": 1},
    )
    up_html = templates.get_template("pages/upload.html").render(
        request=_fake_request("/upload"),
        active_nav="upload",
        page_title="Upload CSV data",
        file_types=("products", "stores", "sales", "inventory", "targets"),
        max_mb=5,
        upload_key_configured=True,
        result=upload_summary,
        upload_error=None,
        selected_type="sales",
    )
    assert "File check passed" in up_html
    assert "UNKNOWN_STORE" in up_html

    qual_data = DataQualityData(
        runs=[
            {
                "run_id": "11111111-1111-1111-1111-111111111111",
                "started_at": datetime.now(timezone.utc),
                "source_label": "data/sample",
                "file_type": "all",
                "status": "SUCCESS",
                "rows_read": 159727,
                "rows_loaded": 159631,
                "rows_skipped": 0,
                "rows_rejected": 96,
                "runtime_ms": 2100,
                "error_message": None,
            }
        ],
        selected_run_id="",
        selected_rule_code="",
        available_rules=["UNKNOWN_STORE", "FUTURE_DATE"],
        rule_counts=[{"rule_code": "UNKNOWN_STORE", "count": 10}],
        issues=[
            {
                "issue_id": 1,
                "run_id": "11111111-1111-1111-1111-111111111111",
                "file_name": "sales_transactions.csv",
                "row_number": 96001,
                "rule_code": "UNKNOWN_STORE",
                "reason": "store_id 'STR-900' does not exist in dim_store.",
                "raw_row": '{"store_id": "STR-900"}',
                "created_at": datetime.now(timezone.utc),
            }
        ],
        total_issues=1,
        page=1,
        page_size=25,
        total_pages=1,
    )
    qual_html = templates.get_template("pages/quality.html").render(
        request=_fake_request("/quality"),
        active_nav="quality",
        page_title="Data quality",
        db_error=None,
        data=qual_data,
    )
    assert "UNKNOWN_STORE" in qual_html
    assert "Pipeline run history" in qual_html

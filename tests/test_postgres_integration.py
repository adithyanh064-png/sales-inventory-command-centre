"""Real PostgreSQL integration tests for pipeline, rerun idempotency, conflicts, critical failure, and queries."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from app.pipeline.load import load_directory, process_single_file
from app.queries.filters import DashboardFilters
from app.queries.inventory import get_inventory_page_data
from app.queries.overview import get_overview_data
from app.queries.quality import get_quality_data
from app.queries.regions import get_regions_data


def test_full_pipeline_rerun_and_dashboard_queries(pg_engine, monkeypatch) -> None:
    sample_dir = Path(__file__).resolve().parents[1] / "data" / "sample"
    assert (sample_dir / "products.csv").exists()

    # 1. Initial load
    summary1 = load_directory(pg_engine, sample_dir)
    assert summary1.status == "SUCCESS"
    assert summary1.rows_loaded > 150000
    assert summary1.rows_rejected == 96  # 84 sales + 12 inventory

    # 2. Second load adds zero rows (identical rows skipped)
    summary2 = load_directory(pg_engine, sample_dir)
    assert summary2.status == "SUCCESS"
    assert summary2.rows_loaded == 0
    assert summary2.rows_skipped == summary1.rows_loaded
    assert summary2.rows_rejected == 96

    with pg_engine.connect() as conn:
        sales_cnt = conn.execute(text("SELECT COUNT(*) FROM fact_sales")).scalar_one()
        assert sales_cnt == 95963

    # 3. Conflict detection: same transaction_id with different amount
    conflict_csv = (
        b"transaction_id,sale_date,store_id,product_id,quantity,unit_price,revenue\n"
        b"TXN-000001,2025-12-01,STR-01,PRD-001,99,999.00,98901.00\n"
        b"TXN-NEW-001,2026-11-30,STR-01,PRD-001,2,45.00,90.00\n"
    )
    # 1 of 2 rejected = 50% > 20% -> triggers CRITICAL_FAILURE rollback!
    crit_summary = process_single_file(pg_engine, "sales", conflict_csv, source_label="conflict_crit.csv")
    assert crit_summary.status == "CRITICAL_FAILURE"
    assert crit_summary.rows_loaded == 0

    with pg_engine.connect() as conn:
        # Ensure TXN-NEW-001 was rolled back
        new_exists = conn.execute(
            text("SELECT COUNT(*) FROM fact_sales WHERE transaction_id = 'TXN-NEW-001'")
        ).scalar_one()
        assert new_exists == 0
        # Ensure critical failure run + CONFLICT issue WERE saved in separate transaction
        crit_run = conn.execute(
            text("SELECT status FROM pipeline_run_log WHERE run_id = CAST(:rid AS uuid)"),
            {"rid": crit_summary.run_id},
        ).scalar_one()
        assert crit_run == "CRITICAL_FAILURE"
        conflict_cnt = conn.execute(
            text("SELECT COUNT(*) FROM data_quality_issues WHERE run_id = CAST(:rid AS uuid) AND rule_code = 'CONFLICT'"),
            {"rid": crit_summary.run_id},
        ).scalar_one()
        assert conflict_cnt == 1

    # 4. Query modules & HTTP pages against real DB
    from sqlalchemy.orm import sessionmaker

    SessionFactory = sessionmaker(bind=pg_engine)
    with SessionFactory() as session:
        ov = get_overview_data(session, DashboardFilters())
        assert ov.total_sales > 0
        assert ov.gross_margin_amount > 0
        assert ov.low_stock_count > 0
        assert len(ov.top_products) == 5

        inv = get_inventory_page_data(session, DashboardFilters())
        assert inv.total_items == 1200  # 20 stores x 60 products
        assert inv.overstock_count > 0

        reg = get_regions_data(session, DashboardFilters())
        assert len(reg.sales_vs_target) == 4
        assert len(reg.top_stores) == 5

        qual = get_quality_data(session)
        assert len(qual.runs) >= 3
        assert qual.total_issues > 0

    # Verify HTTP pages return 200 with real data
    client = TestClient(app)
    for url in ("/", "/inventory", "/regions", "/upload", "/quality"):
        res = client.get(url)
        assert res.status_code == 200
        assert "Database unavailable" not in res.text

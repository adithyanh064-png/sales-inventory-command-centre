"""Pytest fixtures for unit tests and real PostgreSQL integration tests."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError


@pytest.fixture(scope="session")
def pg_engine():
    """Provide a real PostgreSQL engine if DATABASE_URL is configured and reachable."""
    raw_url = os.getenv("DATABASE_URL", "").strip()
    if not raw_url:
        pytest.skip("DATABASE_URL not set; skipping PostgreSQL integration test.")

    if raw_url.startswith("postgres://"):
        raw_url = "postgresql+psycopg://" + raw_url[len("postgres://") :]
    elif raw_url.startswith("postgresql://") and "+psycopg" not in raw_url:
        raw_url = "postgresql+psycopg://" + raw_url[len("postgresql://") :]

    engine = create_engine(raw_url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        engine.dispose()
        pytest.skip(f"PostgreSQL unreachable ({exc}); skipping PostgreSQL integration test.")

    schema_sql = Path(__file__).resolve().parents[1] / "sql" / "schema.sql"
    with engine.begin() as conn:
        conn.execute(
            text(
                "DROP VIEW IF EXISTS v_latest_inventory CASCADE;"
                "DROP TABLE IF EXISTS data_quality_issues, pipeline_run_log, "
                "sales_target, fact_inventory_snapshot, fact_sales, "
                "dim_store, dim_product, dim_date CASCADE;"
            )
        )
        conn.execute(text(schema_sql.read_text(encoding="utf-8")))

    yield engine
    engine.dispose()

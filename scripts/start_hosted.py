"""Prepare a hosted database and start the FastAPI web service.

The schema statements are idempotent. Sample data is loaded only when
BOOTSTRAP_SAMPLE_DATA is enabled and one or more core tables are empty.
"""

from __future__ import annotations

import os
from pathlib import Path

import uvicorn
from sqlalchemy import text

from app.db import get_engine
from app.pipeline.load import load_directory
from scripts.generate_data import generate_dataset


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = PROJECT_ROOT / "sql" / "schema.sql"
SAMPLE_DATA_PATH = PROJECT_ROOT / "data" / "sample"
CORE_TABLES = (
    "dim_product",
    "dim_store",
    "fact_sales",
    "fact_inventory_snapshot",
    "sales_target",
)
SAMPLE_FILES = (
    "products.csv",
    "stores.csv",
    "sales_transactions.csv",
    "inventory_snapshots.csv",
    "targets.csv",
)


def _enabled(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


def prepare_database() -> None:
    """Apply the schema and optionally seed missing demo tables."""
    engine = get_engine()
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")

    with engine.begin() as connection:
        connection.execute(text(schema_sql))

    if not _enabled("BOOTSTRAP_SAMPLE_DATA"):
        return

    if any(not (SAMPLE_DATA_PATH / filename).exists() for filename in SAMPLE_FILES):
        generate_dataset(SAMPLE_DATA_PATH)

    with engine.connect() as connection:
        missing_data = any(
            not bool(
                connection.execute(
                    text(f"SELECT EXISTS (SELECT 1 FROM {table_name} LIMIT 1)")
                ).scalar()
            )
            for table_name in CORE_TABLES
        )

    if missing_data:
        summary = load_directory(engine, SAMPLE_DATA_PATH)
        if summary.status != "SUCCESS":
            raise RuntimeError(summary.error_message or "Sample data bootstrap failed.")


def main() -> None:
    prepare_database()
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("app.main:app", host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()

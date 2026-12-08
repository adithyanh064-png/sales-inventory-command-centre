"""CLI entrypoint to run the CSV pipeline against a directory."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy import text

from app.db import DatabaseUnavailableError, get_engine
from app.pipeline.load import load_directory


def apply_schema(schema_path: Path) -> None:
    """Apply sql/schema.sql to the configured PostgreSQL database."""
    engine = get_engine()
    sql_text = schema_path.read_text(encoding="utf-8")
    with engine.begin() as conn:
        conn.execute(text(sql_text))


def main() -> None:
    parser = argparse.ArgumentParser(description="Load CSV files into Sales & Inventory PostgreSQL database.")
    parser.add_argument("data_dir", type=Path, help="Directory containing the 5 CSV files.")
    parser.add_argument(
        "--apply-schema",
        action="store_true",
        help="Apply sql/schema.sql before loading.",
    )
    args = parser.parse_args()

    try:
        if args.apply_schema:
            schema_file = Path(__file__).resolve().parents[2] / "sql" / "schema.sql"
            apply_schema(schema_file)
            print(f"Applied schema from {schema_file}")

        engine = get_engine()
        summary = load_directory(engine, args.data_dir)
    except DatabaseUnavailableError as exc:
        print(f"Database error: {exc}", file=sys.stderr)
        sys.exit(1)

    print(f"Run ID:        {summary.run_id}")
    print(f"Status:        {summary.status}")
    print(f"Rows read:     {summary.rows_read}")
    print(f"Rows loaded:   {summary.rows_loaded}")
    print(f"Rows skipped:  {summary.rows_skipped}")
    print(f"Rows rejected: {summary.rows_rejected}")
    print(f"Runtime:       {summary.runtime_ms} ms")
    if summary.error_message:
        print(f"Error:         {summary.error_message}")
    if summary.rule_counts:
        print("Rejected by rule:")
        for rule, count in summary.rule_counts.items():
            print(f"  {rule:<20} {count}")

    if summary.status != "SUCCESS":
        sys.exit(1)


if __name__ == "__main__":
    main()

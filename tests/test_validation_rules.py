"""Unit tests for all 9 CSV validation rules, critical ingest errors, and sample data counts."""

from __future__ import annotations

from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.pipeline.ingest import CriticalPipelineError, read_csv_as_text
from app.pipeline.load import detect_conflicts
from app.pipeline.validate import (
    RULE_CONFLICT,
    RULE_DUPLICATE_ROW,
    RULE_FUTURE_DATE,
    RULE_INVALID_DATE,
    RULE_INVALID_NUMBER,
    RULE_MISSING_VALUE,
    RULE_REVENUE_MISMATCH,
    RULE_UNKNOWN_PRODUCT,
    RULE_UNKNOWN_STORE,
    validate_table,
)

REF_DATE = date(2026, 12, 7)


def test_ingest_missing_column_raises_critical_error() -> None:
    bad_csv = b"transaction_id,sale_date,store_id,product_id,quantity,revenue\nTXN-1,2026-11-30,STR-01,PRD-001,2,90.00\n"
    with pytest.raises(CriticalPipelineError) as exc_info:
        read_csv_as_text(bad_csv, "sales", file_name="bad.csv")
    assert "unit_price" in exc_info.value.message


def test_ingest_empty_file_raises_critical_error() -> None:
    with pytest.raises(CriticalPipelineError):
        read_csv_as_text(b"   \n", "sales", file_name="empty.csv")


def test_sales_validation_collects_all_rules() -> None:
    csv_bytes = (
        b"transaction_id,sale_date,store_id,product_id,quantity,unit_price,revenue\n"
        b"TXN-OK,2026-11-30,STR-01,PRD-001,2,45.00,90.00\n"
        b"TXN-MISS,2026-11-30,STR-01,PRD-001,2,,90.00\n"
        b"TXN-NUM,2026-11-30,STR-01,PRD-001,0,45.00,0.00\n"
        b"TXN-STORE,2026-11-30,STR-999,PRD-001,2,45.00,90.00\n"
        b"TXN-PROD,2026-11-30,STR-01,PRD-999,2,45.00,90.00\n"
        b"TXN-BADDATE,2026-13-45,STR-01,PRD-001,2,45.00,90.00\n"
        b"TXN-FUTURE,2099-01-01,STR-01,PRD-001,2,45.00,90.00\n"
        b"TXN-REV,2026-11-30,STR-01,PRD-001,2,45.00,95.00\n"
        b"TXN-OK,2026-11-30,STR-01,PRD-001,2,45.00,90.00\n"
        b"TXN-MULTI,2099-05-01,STR-999,PRD-999,2,45.00,100.00\n"
    )
    table = read_csv_as_text(csv_bytes, "sales", file_name="test_sales.csv")
    result = validate_table(
        table,
        known_stores={"STR-01"},
        known_products={"PRD-001"},
        reference_date=REF_DATE,
    )

    assert len(result.valid_rows) == 1
    assert result.rows_rejected == 9

    rules_by_row: dict[int, set[str]] = {}
    for issue in result.issues:
        rules_by_row.setdefault(issue.row_number, set()).add(issue.rule_code)

    assert RULE_MISSING_VALUE in rules_by_row[2]
    assert RULE_INVALID_NUMBER in rules_by_row[3]
    assert RULE_UNKNOWN_STORE in rules_by_row[4]
    assert RULE_UNKNOWN_PRODUCT in rules_by_row[5]
    assert RULE_INVALID_DATE in rules_by_row[6]
    assert RULE_FUTURE_DATE in rules_by_row[7]
    assert RULE_REVENUE_MISMATCH in rules_by_row[8]
    assert RULE_DUPLICATE_ROW in rules_by_row[9]
    assert rules_by_row[10] == {
        RULE_FUTURE_DATE,
        RULE_UNKNOWN_STORE,
        RULE_UNKNOWN_PRODUCT,
        RULE_REVENUE_MISMATCH,
    }


def test_inventory_validation_rules() -> None:
    csv_bytes = (
        b"snapshot_date,store_id,product_id,stock_on_hand,stock_in_transit\n"
        b"2026-11-30,STR-01,PRD-001,0,10\n"
        b"2026-11-29,STR-01,PRD-001,-1,10\n"
        b"2099-01-01,STR-01,PRD-001,5,0\n"
        b"2026-11-30,STR-01,PRD-001,0,10\n"
    )
    table = read_csv_as_text(csv_bytes, "inventory", file_name="inv.csv")
    result = validate_table(
        table,
        known_stores={"STR-01"},
        known_products={"PRD-001"},
        reference_date=REF_DATE,
    )
    assert len(result.valid_rows) == 1
    counts = Counter(i.rule_code for i in result.issues)
    assert counts[RULE_INVALID_NUMBER] == 1
    assert counts[RULE_FUTURE_DATE] == 1
    assert counts[RULE_DUPLICATE_ROW] == 1


def test_conflict_detection_identifies_identical_vs_changed() -> None:
    csv_bytes = (
        b"transaction_id,sale_date,store_id,product_id,quantity,unit_price,revenue\n"
        b"TXN-1,2026-11-30,STR-01,PRD-001,2,45.00,90.00\n"
        b"TXN-2,2026-11-30,STR-01,PRD-001,3,45.00,135.00\n"
        b"TXN-3,2026-11-30,STR-01,PRD-001,1,45.00,45.00\n"
    )
    table = read_csv_as_text(csv_bytes, "sales", file_name="conflict.csv")
    result = validate_table(
        table,
        known_stores={"STR-01"},
        known_products={"PRD-001"},
        reference_date=REF_DATE,
    )

    existing_override = {
        ("TXN-1",): (date(2026, 11, 30), "STR-01", "PRD-001", 2, Decimal("45.00"), Decimal("90.00")),
        ("TXN-2",): (date(2026, 11, 30), "STR-01", "PRD-001", 99, Decimal("45.00"), Decimal("4455.00")),
    }
    to_insert, skipped = detect_conflicts(None, result, existing_override=existing_override)  # type: ignore[arg-type]

    assert skipped == 1
    assert [r["transaction_id"] for r in to_insert] == ["TXN-3"]
    assert any(i.rule_code == RULE_CONFLICT and i.row_number == 2 for i in result.issues)


def test_sample_data_rejected_counts_match_injected_counts() -> None:
    sample_dir = Path(__file__).resolve().parents[1] / "data" / "sample"
    if not (sample_dir / "sales_transactions.csv").exists():
        pytest.skip("data/sample CSVs not generated yet")

    prod_table = read_csv_as_text(sample_dir / "products.csv", "products")
    store_table = read_csv_as_text(sample_dir / "stores.csv", "stores")
    sales_table = read_csv_as_text(sample_dir / "sales_transactions.csv", "sales")
    inv_table = read_csv_as_text(sample_dir / "inventory_snapshots.csv", "inventory")

    known_products = {r["product_id"] for r in prod_table.rows}
    known_stores = {r["store_id"] for r in store_table.rows}

    sales_res = validate_table(
        sales_table,
        known_stores=known_stores,
        known_products=known_products,
        reference_date=REF_DATE,
    )
    sales_counts = Counter(i.rule_code for i in sales_res.issues)
    assert sales_counts == {
        RULE_DUPLICATE_ROW: 10,
        RULE_FUTURE_DATE: 10,
        RULE_INVALID_DATE: 10,
        RULE_INVALID_NUMBER: 12,
        RULE_MISSING_VALUE: 12,
        RULE_REVENUE_MISMATCH: 10,
        RULE_UNKNOWN_PRODUCT: 10,
        RULE_UNKNOWN_STORE: 10,
    }

    inv_res = validate_table(
        inv_table,
        known_stores=known_stores,
        known_products=known_products,
        reference_date=REF_DATE,
    )
    inv_counts = Counter(i.rule_code for i in inv_res.issues)
    assert inv_counts == {
        RULE_DUPLICATE_ROW: 4,
        RULE_FUTURE_DATE: 4,
        RULE_INVALID_NUMBER: 4,
    }

"""PostgreSQL loader, conflict detector, quarantine writer, and run logger."""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import MAX_REJECTION_RATIO
from app.pipeline.ingest import DEFAULT_FILENAMES, CriticalPipelineError, read_csv_as_text
from app.pipeline.validate import (
    RULE_CONFLICT,
    ValidationIssue,
    ValidationResult,
    validate_table,
)


@dataclass
class PipelineSummary:
    run_id: str
    file_type: str
    source_label: str
    status: str  # SUCCESS | CRITICAL_FAILURE | CHECK_PASSED | CHECK_FAILED
    rows_read: int = 0
    rows_loaded: int = 0
    rows_skipped: int = 0
    rows_rejected: int = 0
    runtime_ms: int = 0
    error_message: str | None = None
    issues: list[ValidationIssue] = field(default_factory=list)
    rule_counts: dict[str, int] = field(default_factory=dict)


def _date_row(d: date) -> dict[str, object]:
    return {
        "date_key": d,
        "year": d.year,
        "month": d.month,
        "month_name": d.strftime("%B"),
        "year_month": d.strftime("%Y-%m"),
        "quarter": (d.month - 1) // 3 + 1,
        "day_of_week": d.isoweekday(),
        "is_weekend": d.isoweekday() >= 6,
    }


def _fetch_known_ids(session: Session) -> tuple[set[str], set[str]]:
    stores = {r[0] for r in session.execute(text("SELECT store_id FROM dim_store")).fetchall()}
    products = {r[0] for r in session.execute(text("SELECT product_id FROM dim_product")).fetchall()}
    return stores, products


def _fetch_existing_map(
    session: Session,
    file_type: str,
    valid_rows: list[dict[str, object]],
) -> dict[tuple[object, ...], tuple[object, ...]]:
    """Fetch existing database records for keys present in valid_rows."""
    existing: dict[tuple[object, ...], tuple[object, ...]] = {}
    if not valid_rows:
        return existing

    if file_type == "products":
        rows = session.execute(
            text(
                "SELECT product_id, product_name, category, unit_cost, list_price, reorder_point "
                "FROM dim_product"
            )
        ).fetchall()
        for r in rows:
            existing[(r[0],)] = (
                r[1],
                r[2],
                Decimal(r[3]).quantize(Decimal("0.01")),
                Decimal(r[4]).quantize(Decimal("0.01")),
                int(r[5]),
            )
    elif file_type == "stores":
        rows = session.execute(
            text("SELECT store_id, store_name, city, state, region FROM dim_store")
        ).fetchall()
        for r in rows:
            existing[(r[0],)] = (r[1], r[2], r[3], r[4])
    elif file_type == "targets":
        rows = session.execute(
            text("SELECT month, region, target_sales FROM sales_target")
        ).fetchall()
        for r in rows:
            existing[(r[0], r[1])] = (Decimal(r[2]).quantize(Decimal("0.01")),)
    elif file_type == "sales":
        txn_ids = [str(r["transaction_id"]) for r in valid_rows]
        chunk_size = 5000
        for i in range(0, len(txn_ids), chunk_size):
            chunk = txn_ids[i : i + chunk_size]
            rows = session.execute(
                text(
                    "SELECT transaction_id, sale_date, store_id, product_id, quantity, unit_price, revenue "
                    "FROM fact_sales WHERE transaction_id = ANY(:ids)"
                ),
                {"ids": chunk},
            ).fetchall()
            for r in rows:
                existing[(r[0],)] = (
                    r[1],
                    r[2],
                    r[3],
                    int(r[4]),
                    Decimal(r[5]).quantize(Decimal("0.01")),
                    Decimal(r[6]).quantize(Decimal("0.01")),
                )
    elif file_type == "inventory":
        dates = sorted({r["snapshot_date"] for r in valid_rows})
        if dates:
            rows = session.execute(
                text(
                    "SELECT snapshot_date, store_id, product_id, stock_on_hand, stock_in_transit "
                    "FROM fact_inventory_snapshot WHERE snapshot_date = ANY(:dates)"
                ),
                {"dates": dates},
            ).fetchall()
            for r in rows:
                existing[(r[0], r[1], r[2])] = (int(r[3]), int(r[4]))

    return existing


def _row_key_and_values(file_type: str, row: dict[str, object]) -> tuple[tuple[object, ...], tuple[object, ...]]:
    if file_type == "products":
        return (row["product_id"],), (
            row["product_name"],
            row["category"],
            row["unit_cost"],
            row["list_price"],
            row["reorder_point"],
        )
    if file_type == "stores":
        return (row["store_id"],), (
            row["store_name"],
            row["city"],
            row["state"],
            row["region"],
        )
    if file_type == "targets":
        return (row["month"], row["region"]), (row["target_sales"],)
    if file_type == "sales":
        return (row["transaction_id"],), (
            row["sale_date"],
            row["store_id"],
            row["product_id"],
            row["quantity"],
            row["unit_price"],
            row["revenue"],
        )
    if file_type == "inventory":
        return (row["snapshot_date"], row["store_id"], row["product_id"]), (
            row["stock_on_hand"],
            row["stock_in_transit"],
        )
    raise ValueError(f"Unsupported file_type: {file_type}")


def detect_conflicts(
    session: Session,
    val_result: ValidationResult,
    *,
    existing_override: dict[tuple[object, ...], tuple[object, ...]] | None = None,
) -> tuple[list[dict[str, object]], int]:
    """Partition valid_rows into (rows_to_insert, skipped_count), appending CONFLICT issues."""
    existing = (
        existing_override
        if existing_override is not None
        else _fetch_existing_map(session, val_result.file_type, val_result.valid_rows)
    )

    to_insert: list[dict[str, object]] = []
    skipped = 0

    for row in val_result.valid_rows:
        key, vals = _row_key_and_values(val_result.file_type, row)
        if key in existing:
            if existing[key] == vals:
                skipped += 1
            else:
                row_num = int(row["_row_number"])  # type: ignore[arg-type]
                raw_row = dict(row["_raw_row"])  # type: ignore[arg-type]
                val_result.issues.append(
                    ValidationIssue(
                        file_name=val_result.file_name,
                        row_number=row_num,
                        raw_row=raw_row,
                        rule_code=RULE_CONFLICT,
                        reason=f"Key {key} already exists in database with different values.",
                    )
                )
                val_result.rejected_row_numbers.add(row_num)
        else:
            to_insert.append(row)

    return to_insert, skipped


def _insert_dim_dates(session: Session, dates: set[date]) -> None:
    if not dates:
        return
    params = [_date_row(d) for d in sorted(dates)]
    session.execute(
        text(
            "INSERT INTO dim_date (date_key, year, month, month_name, year_month, quarter, day_of_week, is_weekend) "
            "VALUES (:date_key, :year, :month, :month_name, :year_month, :quarter, :day_of_week, :is_weekend) "
            "ON CONFLICT (date_key) DO NOTHING"
        ),
        params,
    )


def _insert_valid_rows(session: Session, file_type: str, rows: list[dict[str, object]]) -> int:
    if not rows:
        return 0

    clean_rows = [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows]

    if file_type == "products":
        session.execute(
            text(
                "INSERT INTO dim_product (product_id, product_name, category, unit_cost, list_price, reorder_point) "
                "VALUES (:product_id, :product_name, :category, :unit_cost, :list_price, :reorder_point)"
            ),
            clean_rows,
        )
    elif file_type == "stores":
        session.execute(
            text(
                "INSERT INTO dim_store (store_id, store_name, city, state, region) "
                "VALUES (:store_id, :store_name, :city, :state, :region)"
            ),
            clean_rows,
        )
    elif file_type == "targets":
        session.execute(
            text(
                "INSERT INTO sales_target (month, region, target_sales) "
                "VALUES (:month, :region, :target_sales)"
            ),
            clean_rows,
        )
    elif file_type == "sales":
        _insert_dim_dates(session, {r["sale_date"] for r in clean_rows})  # type: ignore[misc]
        chunk_size = 5000
        stmt = text(
            "INSERT INTO fact_sales (transaction_id, sale_date, store_id, product_id, quantity, unit_price, revenue) "
            "VALUES (:transaction_id, :sale_date, :store_id, :product_id, :quantity, :unit_price, :revenue)"
        )
        for i in range(0, len(clean_rows), chunk_size):
            session.execute(stmt, clean_rows[i : i + chunk_size])
    elif file_type == "inventory":
        _insert_dim_dates(session, {r["snapshot_date"] for r in clean_rows})  # type: ignore[misc]
        chunk_size = 5000
        stmt = text(
            "INSERT INTO fact_inventory_snapshot "
            "(snapshot_date, store_id, product_id, stock_on_hand, stock_in_transit) "
            "VALUES (:snapshot_date, :store_id, :product_id, :stock_on_hand, :stock_in_transit)"
        )
        for i in range(0, len(clean_rows), chunk_size):
            session.execute(stmt, clean_rows[i : i + chunk_size])

    return len(clean_rows)


def _persist_run_and_issues(
    session: Session,
    *,
    run_id: str,
    started_at: datetime,
    source_label: str,
    file_type: str,
    status: str,
    rows_read: int,
    rows_loaded: int,
    rows_skipped: int,
    rows_rejected: int,
    runtime_ms: int,
    error_message: str | None,
    issues: list[ValidationIssue],
) -> None:
    session.execute(
        text(
            "INSERT INTO pipeline_run_log "
            "(run_id, started_at, finished_at, source_label, file_type, status, "
            "rows_read, rows_loaded, rows_skipped, rows_rejected, runtime_ms, error_message) "
            "VALUES (:run_id, :started_at, :finished_at, :source_label, :file_type, :status, "
            ":rows_read, :rows_loaded, :rows_skipped, :rows_rejected, :runtime_ms, :error_message)"
        ),
        {
            "run_id": uuid.UUID(run_id),
            "started_at": started_at,
            "finished_at": datetime.now(timezone.utc),
            "source_label": source_label[:200],
            "file_type": file_type,
            "status": status,
            "rows_read": rows_read,
            "rows_loaded": rows_loaded,
            "rows_skipped": rows_skipped,
            "rows_rejected": rows_rejected,
            "runtime_ms": runtime_ms,
            "error_message": error_message,
        },
    )

    if issues:
        issue_params = [
            {
                "run_id": uuid.UUID(run_id),
                "file_name": issue.file_name[:120],
                "row_number": issue.row_number,
                "raw_row": json.dumps(issue.raw_row),
                "rule_code": issue.rule_code,
                "reason": issue.reason,
            }
            for issue in issues
        ]
        chunk_size = 2000
        stmt = text(
            "INSERT INTO data_quality_issues (run_id, file_name, row_number, raw_row, rule_code, reason) "
            "VALUES (:run_id, :file_name, :row_number, CAST(:raw_row AS jsonb), :rule_code, :reason)"
        )
        for i in range(0, len(issue_params), chunk_size):
            session.execute(stmt, issue_params[i : i + chunk_size])


def _summarise_rules(issues: list[ValidationIssue]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for issue in issues:
        counts[issue.rule_code] = counts.get(issue.rule_code, 0) + 1
    return dict(sorted(counts.items()))


def process_single_file(
    engine: Engine,
    file_type: str,
    source: Path | bytes | BinaryIO,
    *,
    source_label: str,
    dry_run: bool = False,
    reference_date: date | None = None,
) -> PipelineSummary:
    """Ingest, validate, check conflicts, and (unless dry_run) load a single CSV file."""
    t0 = time.perf_counter()
    started_at = datetime.now(timezone.utc)
    run_id = str(uuid.uuid4())
    SessionFactory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    try:
        table = read_csv_as_text(source, file_type, file_name=source_label)
    except CriticalPipelineError as exc:
        runtime_ms = int((time.perf_counter() - t0) * 1000)
        if not dry_run:
            with SessionFactory() as log_session:
                _persist_run_and_issues(
                    log_session,
                    run_id=run_id,
                    started_at=started_at,
                    source_label=source_label,
                    file_type=file_type,
                    status="CRITICAL_FAILURE",
                    rows_read=0,
                    rows_loaded=0,
                    rows_skipped=0,
                    rows_rejected=0,
                    runtime_ms=runtime_ms,
                    error_message=exc.message,
                    issues=[],
                )
                log_session.commit()
        return PipelineSummary(
            run_id=run_id,
            file_type=file_type,
            source_label=source_label,
            status="CRITICAL_FAILURE" if not dry_run else "CHECK_FAILED",
            runtime_ms=runtime_ms,
            error_message=exc.message,
        )

    with SessionFactory() as session:
        known_stores, known_products = _fetch_known_ids(session)
        val_result = validate_table(
            table,
            known_stores=known_stores if file_type in ("sales", "inventory") else None,
            known_products=known_products if file_type in ("sales", "inventory") else None,
            reference_date=reference_date,
        )
        to_insert, skipped = detect_conflicts(session, val_result)

        is_critical = (
            val_result.rows_read > 0 and val_result.rejection_ratio > MAX_REJECTION_RATIO
        )
        if is_critical:
            pct = val_result.rejection_ratio * 100
            err_msg = (
                f"Critical failure: {val_result.rows_rejected} of {val_result.rows_read} rows "
                f"({pct:.1f}%) were rejected, exceeding the {int(MAX_REJECTION_RATIO * 100)}% limit. "
                "No rows were loaded."
            )
            runtime_ms = int((time.perf_counter() - t0) * 1000)
            session.rollback()
            if not dry_run:
                with SessionFactory() as log_session:
                    _persist_run_and_issues(
                        log_session,
                        run_id=run_id,
                        started_at=started_at,
                        source_label=source_label,
                        file_type=file_type,
                        status="CRITICAL_FAILURE",
                        rows_read=val_result.rows_read,
                        rows_loaded=0,
                        rows_skipped=0,
                        rows_rejected=val_result.rows_rejected,
                        runtime_ms=runtime_ms,
                        error_message=err_msg,
                        issues=val_result.issues,
                    )
                    log_session.commit()
            return PipelineSummary(
                run_id=run_id,
                file_type=file_type,
                source_label=source_label,
                status="CRITICAL_FAILURE" if not dry_run else "CHECK_FAILED",
                rows_read=val_result.rows_read,
                rows_loaded=0,
                rows_skipped=0,
                rows_rejected=val_result.rows_rejected,
                runtime_ms=runtime_ms,
                error_message=err_msg,
                issues=val_result.issues,
                rule_counts=_summarise_rules(val_result.issues),
            )

        if dry_run:
            runtime_ms = int((time.perf_counter() - t0) * 1000)
            return PipelineSummary(
                run_id=run_id,
                file_type=file_type,
                source_label=source_label,
                status="CHECK_PASSED",
                rows_read=val_result.rows_read,
                rows_loaded=len(to_insert),
                rows_skipped=skipped,
                rows_rejected=val_result.rows_rejected,
                runtime_ms=runtime_ms,
                issues=val_result.issues,
                rule_counts=_summarise_rules(val_result.issues),
            )

        loaded = _insert_valid_rows(session, file_type, to_insert)
        runtime_ms = int((time.perf_counter() - t0) * 1000)
        _persist_run_and_issues(
            session,
            run_id=run_id,
            started_at=started_at,
            source_label=source_label,
            file_type=file_type,
            status="SUCCESS",
            rows_read=val_result.rows_read,
            rows_loaded=loaded,
            rows_skipped=skipped,
            rows_rejected=val_result.rows_rejected,
            runtime_ms=runtime_ms,
            error_message=None,
            issues=val_result.issues,
        )
        session.commit()

        return PipelineSummary(
            run_id=run_id,
            file_type=file_type,
            source_label=source_label,
            status="SUCCESS",
            rows_read=val_result.rows_read,
            rows_loaded=loaded,
            rows_skipped=skipped,
            rows_rejected=val_result.rows_rejected,
            runtime_ms=runtime_ms,
            issues=val_result.issues,
            rule_counts=_summarise_rules(val_result.issues),
        )


def load_directory(
    engine: Engine,
    data_dir: Path,
    *,
    reference_date: date | None = None,
) -> PipelineSummary:
    """Load all 5 files in order (products, stores, sales, inventory, targets) in one data transaction.

    On any critical failure, rolls back all dimension/fact writes and records the
    CRITICAL_FAILURE run log and its issues in a separate transaction.
    """
    t0 = time.perf_counter()
    started_at = datetime.now(timezone.utc)
    run_id = str(uuid.uuid4())
    SessionFactory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    load_order = ("products", "stores", "sales", "inventory", "targets")
    all_issues: list[ValidationIssue] = []
    total_read = 0
    total_loaded = 0
    total_skipped = 0
    total_rejected = 0

    try:
        tables = {}
        for ftype in load_order:
            fpath = data_dir / DEFAULT_FILENAMES[ftype]
            tables[ftype] = read_csv_as_text(fpath, ftype, file_name=fpath.name)
    except CriticalPipelineError as exc:
        runtime_ms = int((time.perf_counter() - t0) * 1000)
        with SessionFactory() as log_session:
            _persist_run_and_issues(
                log_session,
                run_id=run_id,
                started_at=started_at,
                source_label=str(data_dir),
                file_type="all",
                status="CRITICAL_FAILURE",
                rows_read=0,
                rows_loaded=0,
                rows_skipped=0,
                rows_rejected=0,
                runtime_ms=runtime_ms,
                error_message=exc.message,
                issues=[],
            )
            log_session.commit()
        return PipelineSummary(
            run_id=run_id,
            file_type="all",
            source_label=str(data_dir),
            status="CRITICAL_FAILURE",
            runtime_ms=runtime_ms,
            error_message=exc.message,
        )

    with SessionFactory() as session:
        known_stores, known_products = _fetch_known_ids(session)

        for ftype in load_order:
            table = tables[ftype]
            val_result = validate_table(
                table,
                known_stores=known_stores if ftype in ("sales", "inventory") else None,
                known_products=known_products if ftype in ("sales", "inventory") else None,
                reference_date=reference_date,
            )
            to_insert, skipped = detect_conflicts(session, val_result)
            total_read += val_result.rows_read
            total_skipped += skipped
            total_rejected += val_result.rows_rejected
            all_issues.extend(val_result.issues)

            if val_result.rows_read > 0 and val_result.rejection_ratio > MAX_REJECTION_RATIO:
                pct = val_result.rejection_ratio * 100
                err_msg = (
                    f"Critical failure in {table.file_name}: {val_result.rows_rejected} of "
                    f"{val_result.rows_read} rows ({pct:.1f}%) rejected, exceeding "
                    f"{int(MAX_REJECTION_RATIO * 100)}% limit. Rolled back entire batch."
                )
                session.rollback()
                runtime_ms = int((time.perf_counter() - t0) * 1000)
                with SessionFactory() as log_session:
                    _persist_run_and_issues(
                        log_session,
                        run_id=run_id,
                        started_at=started_at,
                        source_label=str(data_dir),
                        file_type="all",
                        status="CRITICAL_FAILURE",
                        rows_read=total_read,
                        rows_loaded=0,
                        rows_skipped=0,
                        rows_rejected=total_rejected,
                        runtime_ms=runtime_ms,
                        error_message=err_msg,
                        issues=all_issues,
                    )
                    log_session.commit()
                return PipelineSummary(
                    run_id=run_id,
                    file_type="all",
                    source_label=str(data_dir),
                    status="CRITICAL_FAILURE",
                    rows_read=total_read,
                    rows_loaded=0,
                    rows_skipped=0,
                    rows_rejected=total_rejected,
                    runtime_ms=runtime_ms,
                    error_message=err_msg,
                    issues=all_issues,
                    rule_counts=_summarise_rules(all_issues),
                )

            loaded_now = _insert_valid_rows(session, ftype, to_insert)
            total_loaded += loaded_now

            if ftype == "products":
                known_products.update(str(r["product_id"]) for r in to_insert)
            elif ftype == "stores":
                known_stores.update(str(r["store_id"]) for r in to_insert)

        runtime_ms = int((time.perf_counter() - t0) * 1000)
        _persist_run_and_issues(
            session,
            run_id=run_id,
            started_at=started_at,
            source_label=str(data_dir),
            file_type="all",
            status="SUCCESS",
            rows_read=total_read,
            rows_loaded=total_loaded,
            rows_skipped=total_skipped,
            rows_rejected=total_rejected,
            runtime_ms=runtime_ms,
            error_message=None,
            issues=all_issues,
        )
        session.commit()

    return PipelineSummary(
        run_id=run_id,
        file_type="all",
        source_label=str(data_dir),
        status="SUCCESS",
        rows_read=total_read,
        rows_loaded=total_loaded,
        rows_skipped=total_skipped,
        rows_rejected=total_rejected,
        runtime_ms=runtime_ms,
        issues=all_issues,
        rule_counts=_summarise_rules(all_issues),
    )

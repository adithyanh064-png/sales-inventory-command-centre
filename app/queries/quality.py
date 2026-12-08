"""SQL queries for the Data quality page."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session


@dataclass
class DataQualityData:
    runs: list[dict[str, object]]
    selected_run_id: str
    selected_rule_code: str
    available_rules: list[str]
    rule_counts: list[dict[str, object]]
    issues: list[dict[str, object]]
    total_issues: int
    page: int
    page_size: int
    total_pages: int


def get_quality_data(
    session: Session,
    *,
    run_id: str = "",
    rule_code: str = "",
    page: int = 1,
    page_size: int = 25,
) -> DataQualityData:
    """Fetch pipeline run history and filterable rejected row details."""
    run_rows = session.execute(
        text(
            """
            SELECT
                run_id::text,
                started_at,
                source_label,
                file_type,
                status,
                rows_read,
                rows_loaded,
                rows_skipped,
                rows_rejected,
                runtime_ms,
                error_message
            FROM pipeline_run_log
            ORDER BY started_at DESC
            LIMIT 50
            """
        )
    ).fetchall()

    runs = [
        {
            "run_id": r[0],
            "started_at": r[1],
            "source_label": r[2],
            "file_type": r[3],
            "status": r[4],
            "rows_read": int(r[5]),
            "rows_loaded": int(r[6]),
            "rows_skipped": int(r[7]),
            "rows_rejected": int(r[8]),
            "runtime_ms": int(r[9]),
            "error_message": r[10],
        }
        for r in run_rows
    ]

    # Validate run_id UUID if provided
    clean_run_id = ""
    if run_id.strip():
        try:
            clean_run_id = str(uuid.UUID(run_id.strip()))
        except ValueError:
            clean_run_id = ""

    clean_rule = rule_code.strip()

    available_rules = [
        r[0]
        for r in session.execute(
            text("SELECT DISTINCT rule_code FROM data_quality_issues ORDER BY rule_code")
        ).fetchall()
    ]

    # Rule counts summary (optionally scoped to selected run)
    rc_params: dict[str, object] = {}
    rc_where = ""
    if clean_run_id:
        rc_where = "WHERE run_id = CAST(:run_id AS uuid)"
        rc_params["run_id"] = clean_run_id

    rc_rows = session.execute(
        text(
            f"""
            SELECT rule_code, COUNT(*) AS cnt
            FROM data_quality_issues
            {rc_where}
            GROUP BY rule_code
            ORDER BY cnt DESC, rule_code
            """
        ),
        rc_params,
    ).fetchall()
    rule_counts = [{"rule_code": r[0], "count": int(r[1])} for r in rc_rows]

    # Issues filter
    i_params: dict[str, object] = {}
    i_clauses: list[str] = []
    if clean_run_id:
        i_clauses.append("dqi.run_id = CAST(:run_id AS uuid)")
        i_params["run_id"] = clean_run_id
    if clean_rule:
        i_clauses.append("dqi.rule_code = :rule_code")
        i_params["rule_code"] = clean_rule
    i_where = ("WHERE " + " AND ".join(i_clauses)) if i_clauses else ""

    total_row = session.execute(
        text(f"SELECT COUNT(*) FROM data_quality_issues dqi {i_where}"),
        i_params,
    ).fetchone()
    total_issues = int(total_row[0]) if total_row else 0
    total_pages = max(1, (total_issues + page_size - 1) // page_size)
    safe_page = max(1, min(page, total_pages))
    offset = (safe_page - 1) * page_size

    i_params["limit"] = page_size
    i_params["offset"] = offset
    issue_rows = session.execute(
        text(
            f"""
            SELECT
                dqi.issue_id,
                dqi.run_id::text,
                dqi.file_name,
                dqi.row_number,
                dqi.rule_code,
                dqi.reason,
                dqi.raw_row,
                dqi.created_at
            FROM data_quality_issues dqi
            {i_where}
            ORDER BY dqi.created_at DESC, dqi.issue_id DESC
            LIMIT :limit OFFSET :offset
            """
        ),
        i_params,
    ).fetchall()

    issues = []
    for r in issue_rows:
        raw_obj = r[6]
        raw_display = json.dumps(raw_obj, ensure_ascii=True) if isinstance(raw_obj, dict) else str(raw_obj)
        issues.append(
            {
                "issue_id": int(r[0]),
                "run_id": r[1],
                "file_name": r[2],
                "row_number": int(r[3]),
                "rule_code": r[4],
                "reason": r[5],
                "raw_row": raw_display,
                "created_at": r[7],
            }
        )

    return DataQualityData(
        runs=runs,
        selected_run_id=clean_run_id,
        selected_rule_code=clean_rule,
        available_rules=available_rules,
        rule_counts=rule_counts,
        issues=issues,
        total_issues=total_issues,
        page=safe_page,
        page_size=page_size,
        total_pages=total_pages,
    )

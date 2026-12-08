"""CSV ingestion and column standardisation."""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

import pandas as pd

REQUIRED_COLUMNS: dict[str, tuple[str, ...]] = {
    "products": ("product_id", "product_name", "category", "unit_cost", "list_price", "reorder_point"),
    "stores": ("store_id", "store_name", "city", "state", "region"),
    "sales": ("transaction_id", "sale_date", "store_id", "product_id", "quantity", "unit_price", "revenue"),
    "inventory": ("snapshot_date", "store_id", "product_id", "stock_on_hand", "stock_in_transit"),
    "targets": ("month", "region", "target_sales"),
}

DEFAULT_FILENAMES: dict[str, str] = {
    "products": "products.csv",
    "stores": "stores.csv",
    "sales": "sales_transactions.csv",
    "inventory": "inventory_snapshots.csv",
    "targets": "targets.csv",
}


class CriticalPipelineError(Exception):
    """Raised when a file cannot be parsed or is missing required columns."""

    def __init__(self, message: str, rule_code: str = "CRITICAL_ERROR") -> None:
        super().__init__(message)
        self.message = message
        self.rule_code = rule_code


@dataclass
class IngestedTable:
    file_type: str
    file_name: str
    columns: list[str]
    rows: list[dict[str, str]]


def standardise_column_name(name: str) -> str:
    """Normalise a CSV header to lowercase snake_case."""
    return "_".join(str(name).strip().lower().split())


def read_csv_as_text(source: Path | bytes | BinaryIO, file_type: str, file_name: str | None = None) -> IngestedTable:
    """Read a CSV file strictly as text, standardise columns, and verify required headers."""
    if file_type not in REQUIRED_COLUMNS:
        raise CriticalPipelineError(f"Unsupported file type '{file_type}'.")

    resolved_name = file_name or (source.name if isinstance(source, Path) else DEFAULT_FILENAMES[file_type])

    try:
        if isinstance(source, Path):
            if not source.exists():
                raise CriticalPipelineError(f"File not found: {source}")
            raw_bytes = source.read_bytes()
        elif isinstance(source, bytes):
            raw_bytes = source
        else:
            raw_bytes = source.read()
    except CriticalPipelineError:
        raise
    except OSError as exc:
        raise CriticalPipelineError(f"Could not read {resolved_name}: {exc}") from exc

    if not raw_bytes.strip():
        raise CriticalPipelineError(f"The file {resolved_name} is empty. Add a CSV header and data rows.")

    try:
        df = pd.read_csv(
            io.BytesIO(raw_bytes),
            dtype=str,
            keep_default_na=False,
            na_filter=False,
            encoding="utf-8-sig",
        )
    except Exception as exc:
        raise CriticalPipelineError(
            f"Could not parse {resolved_name} as a valid CSV file. Check encoding and delimiters."
        ) from exc

    df.columns = [standardise_column_name(c) for c in df.columns]
    cols = list(df.columns)

    required = REQUIRED_COLUMNS[file_type]
    missing = [col for col in required if col not in cols]
    if missing:
        missing_str = ", ".join(missing)
        raise CriticalPipelineError(
            f"The file is missing the column{'s' if len(missing) > 1 else ''} {missing_str}. "
            "Add it and upload again."
        )

    rows: list[dict[str, str]] = []
    for record in df.to_dict(orient="records"):
        cleaned = {str(k): str(v).strip() for k, v in record.items()}
        rows.append(cleaned)

    return IngestedTable(
        file_type=file_type,
        file_name=resolved_name,
        columns=cols,
        rows=rows,
    )

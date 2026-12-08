"""Hand-written validation rules for all five CSV file types."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

from app.config import REGIONS
from app.pipeline.ingest import REQUIRED_COLUMNS, IngestedTable

# Explicit rule codes per Architecture.md
RULE_MISSING_VALUE = "MISSING_VALUE"
RULE_INVALID_NUMBER = "INVALID_NUMBER"
RULE_UNKNOWN_STORE = "UNKNOWN_STORE"
RULE_UNKNOWN_PRODUCT = "UNKNOWN_PRODUCT"
RULE_INVALID_DATE = "INVALID_DATE"
RULE_FUTURE_DATE = "FUTURE_DATE"
RULE_REVENUE_MISMATCH = "REVENUE_MISMATCH"
RULE_DUPLICATE_ROW = "DUPLICATE_ROW"
RULE_CONFLICT = "CONFLICT"


@dataclass(frozen=True)
class ValidationIssue:
    file_name: str
    row_number: int  # 1-indexed data row number (excluding header, or CSV line = row_number + 1)
    raw_row: dict[str, str]
    rule_code: str
    reason: str


@dataclass
class ValidationResult:
    file_type: str
    file_name: str
    rows_read: int
    valid_rows: list[dict[str, object]] = field(default_factory=list)
    issues: list[ValidationIssue] = field(default_factory=list)
    rejected_row_numbers: set[int] = field(default_factory=set)

    @property
    def rows_rejected(self) -> int:
        return len(self.rejected_row_numbers)

    @property
    def rejection_ratio(self) -> float:
        if self.rows_read == 0:
            return 0.0
        return self.rows_rejected / self.rows_read


def _parse_iso_date(raw: str) -> date | None:
    """Parse strict YYYY-MM-DD date string."""
    if len(raw) != 10 or raw[4] != "-" or raw[7] != "-":
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def _parse_month_date(raw: str) -> date | None:
    """Parse YYYY-MM or YYYY-MM-01 into the first day of that month."""
    if len(raw) == 7 and raw[4] == "-":
        try:
            return date.fromisoformat(f"{raw}-01")
        except ValueError:
            return None
    if len(raw) == 10 and raw[4] == "-" and raw[7] == "-":
        parsed = _parse_iso_date(raw)
        if parsed and parsed.day == 1:
            return parsed
    return None


def _parse_decimal(raw: str) -> Decimal | None:
    try:
        val = Decimal(raw)
        if not val.is_finite():
            return None
        return val
    except (InvalidOperation, ValueError):
        return None


def _parse_int(raw: str) -> int | None:
    try:
        # Reject floats like "1.5"
        if "." in raw:
            d = Decimal(raw)
            if d != int(d):
                return None
            return int(d)
        return int(raw)
    except (InvalidOperation, ValueError):
        return None


def validate_table(
    table: IngestedTable,
    *,
    known_stores: set[str] | None = None,
    known_products: set[str] | None = None,
    reference_date: date | None = None,
) -> ValidationResult:
    """Validate every row of an ingested table, collecting all failed rules per row."""
    today = reference_date or date.today()
    file_type = table.file_type
    required_cols = REQUIRED_COLUMNS[file_type]

    result = ValidationResult(
        file_type=file_type,
        file_name=table.file_name,
        rows_read=len(table.rows),
    )

    seen_keys: set[tuple[object, ...]] = set()

    for idx, raw in enumerate(table.rows, start=1):
        row_issues: list[ValidationIssue] = []

        def flag(rule: str, reason: str) -> None:
            row_issues.append(
                ValidationIssue(
                    file_name=table.file_name,
                    row_number=idx,
                    raw_row=dict(raw),
                    rule_code=rule,
                    reason=reason,
                )
            )

        # 1. MISSING_VALUE across all required fields
        missing_fields = [col for col in required_cols if not raw.get(col, "").strip()]
        if missing_fields:
            flag(
                RULE_MISSING_VALUE,
                f"Missing required value for: {', '.join(missing_fields)}.",
            )

        parsed_row: dict[str, object] | None = None
        row_key: tuple[object, ...] | None = None

        if file_type == "products":
            pid = raw.get("product_id", "")
            pname = raw.get("product_name", "")
            cat = raw.get("category", "")
            unit_cost = _parse_decimal(raw.get("unit_cost", "")) if raw.get("unit_cost") else None
            list_price = _parse_decimal(raw.get("list_price", "")) if raw.get("list_price") else None
            reorder_pt = _parse_int(raw.get("reorder_point", "")) if raw.get("reorder_point") else None

            if raw.get("unit_cost") and (unit_cost is None or unit_cost <= 0):
                flag(RULE_INVALID_NUMBER, f"unit_cost '{raw.get('unit_cost')}' must be greater than zero.")
            if raw.get("list_price") and (list_price is None or list_price <= 0):
                flag(RULE_INVALID_NUMBER, f"list_price '{raw.get('list_price')}' must be greater than zero.")
            if raw.get("reorder_point") and (reorder_pt is None or reorder_pt < 0):
                flag(RULE_INVALID_NUMBER, f"reorder_point '{raw.get('reorder_point')}' must be zero or more.")

            if pid:
                row_key = (pid,)
                if row_key in seen_keys:
                    flag(RULE_DUPLICATE_ROW, f"Duplicate product_id '{pid}' in file.")

            if not row_issues and unit_cost is not None and list_price is not None and reorder_pt is not None:
                parsed_row = {
                    "product_id": pid,
                    "product_name": pname,
                    "category": cat,
                    "unit_cost": unit_cost.quantize(Decimal("0.01")),
                    "list_price": list_price.quantize(Decimal("0.01")),
                    "reorder_point": reorder_pt,
                }

        elif file_type == "stores":
            sid = raw.get("store_id", "")
            sname = raw.get("store_name", "")
            city = raw.get("city", "")
            state = raw.get("state", "")
            region = raw.get("region", "")

            if region and region not in REGIONS:
                flag(RULE_MISSING_VALUE, f"region '{region}' must be one of {', '.join(REGIONS)}.")

            if sid:
                row_key = (sid,)
                if row_key in seen_keys:
                    flag(RULE_DUPLICATE_ROW, f"Duplicate store_id '{sid}' in file.")

            if not row_issues:
                parsed_row = {
                    "store_id": sid,
                    "store_name": sname,
                    "city": city,
                    "state": state,
                    "region": region,
                }

        elif file_type == "sales":
            txn_id = raw.get("transaction_id", "")
            raw_date = raw.get("sale_date", "")
            sid = raw.get("store_id", "")
            pid = raw.get("product_id", "")
            raw_qty = raw.get("quantity", "")
            raw_price = raw.get("unit_price", "")
            raw_rev = raw.get("revenue", "")

            sale_date = _parse_iso_date(raw_date) if raw_date else None
            if raw_date and sale_date is None:
                flag(RULE_INVALID_DATE, f"sale_date '{raw_date}' is not a valid YYYY-MM-DD date.")
            elif sale_date is not None and sale_date > today:
                flag(RULE_FUTURE_DATE, f"sale_date '{sale_date.isoformat()}' is after today ({today.isoformat()}).")

            if sid and known_stores is not None and sid not in known_stores:
                flag(RULE_UNKNOWN_STORE, f"store_id '{sid}' does not exist in dim_store.")
            if pid and known_products is not None and pid not in known_products:
                flag(RULE_UNKNOWN_PRODUCT, f"product_id '{pid}' does not exist in dim_product.")

            qty = _parse_int(raw_qty) if raw_qty else None
            unit_price = _parse_decimal(raw_price) if raw_price else None
            revenue = _parse_decimal(raw_rev) if raw_rev else None

            if raw_qty and (qty is None or qty <= 0):
                flag(RULE_INVALID_NUMBER, f"quantity '{raw_qty}' must be a whole number above zero.")
            if raw_price and (unit_price is None or unit_price <= 0):
                flag(RULE_INVALID_NUMBER, f"unit_price '{raw_price}' must be above zero.")
            if raw_rev and (revenue is None or revenue <= 0):
                flag(RULE_INVALID_NUMBER, f"revenue '{raw_rev}' must be above zero.")

            if qty is not None and qty > 0 and unit_price is not None and unit_price > 0 and revenue is not None:
                expected_rev = (Decimal(qty) * unit_price).quantize(Decimal("0.01"))
                if abs(revenue - expected_rev) > Decimal("0.01"):
                    flag(
                        RULE_REVENUE_MISMATCH,
                        f"revenue {revenue:.2f} differs from quantity x unit_price ({expected_rev:.2f}).",
                    )

            if txn_id:
                row_key = (txn_id,)
                if row_key in seen_keys:
                    flag(RULE_DUPLICATE_ROW, f"Duplicate transaction_id '{txn_id}' in file.")

            if not row_issues and sale_date is not None and qty is not None and unit_price is not None and revenue is not None:
                parsed_row = {
                    "transaction_id": txn_id,
                    "sale_date": sale_date,
                    "store_id": sid,
                    "product_id": pid,
                    "quantity": qty,
                    "unit_price": unit_price.quantize(Decimal("0.01")),
                    "revenue": revenue.quantize(Decimal("0.01")),
                }

        elif file_type == "inventory":
            raw_date = raw.get("snapshot_date", "")
            sid = raw.get("store_id", "")
            pid = raw.get("product_id", "")
            raw_on_hand = raw.get("stock_on_hand", "")
            raw_in_transit = raw.get("stock_in_transit", "")

            snap_date = _parse_iso_date(raw_date) if raw_date else None
            if raw_date and snap_date is None:
                flag(RULE_INVALID_DATE, f"snapshot_date '{raw_date}' is not a valid YYYY-MM-DD date.")
            elif snap_date is not None and snap_date > today:
                flag(RULE_FUTURE_DATE, f"snapshot_date '{snap_date.isoformat()}' is after today ({today.isoformat()}).")

            if sid and known_stores is not None and sid not in known_stores:
                flag(RULE_UNKNOWN_STORE, f"store_id '{sid}' does not exist in dim_store.")
            if pid and known_products is not None and pid not in known_products:
                flag(RULE_UNKNOWN_PRODUCT, f"product_id '{pid}' does not exist in dim_product.")

            on_hand = _parse_int(raw_on_hand) if raw_on_hand else None
            in_transit = _parse_int(raw_in_transit) if raw_in_transit else None

            if raw_on_hand and (on_hand is None or on_hand < 0):
                flag(RULE_INVALID_NUMBER, f"stock_on_hand '{raw_on_hand}' must be zero or more.")
            if raw_in_transit and (in_transit is None or in_transit < 0):
                flag(RULE_INVALID_NUMBER, f"stock_in_transit '{raw_in_transit}' must be zero or more.")

            if snap_date is not None and sid and pid:
                row_key = (snap_date, sid, pid)
                if row_key in seen_keys:
                    flag(
                        RULE_DUPLICATE_ROW,
                        f"Duplicate snapshot for ({snap_date.isoformat()}, {sid}, {pid}) in file.",
                    )

            if not row_issues and snap_date is not None and on_hand is not None and in_transit is not None:
                parsed_row = {
                    "snapshot_date": snap_date,
                    "store_id": sid,
                    "product_id": pid,
                    "stock_on_hand": on_hand,
                    "stock_in_transit": in_transit,
                }

        elif file_type == "targets":
            raw_month = raw.get("month", "")
            region = raw.get("region", "")
            raw_target = raw.get("target_sales", "")

            month_date = _parse_month_date(raw_month) if raw_month else None
            if raw_month and month_date is None:
                flag(RULE_INVALID_DATE, f"month '{raw_month}' must be YYYY-MM or YYYY-MM-01.")

            if region and region not in REGIONS:
                flag(RULE_UNKNOWN_STORE, f"region '{region}' must be one of {', '.join(REGIONS)}.")

            target_sales = _parse_decimal(raw_target) if raw_target else None
            if raw_target and (target_sales is None or target_sales <= 0):
                flag(RULE_INVALID_NUMBER, f"target_sales '{raw_target}' must be greater than zero.")

            if month_date is not None and region:
                row_key = (month_date, region)
                if row_key in seen_keys:
                    flag(RULE_DUPLICATE_ROW, f"Duplicate target for ({month_date.strftime('%Y-%m')}, {region}) in file.")

            if not row_issues and month_date is not None and target_sales is not None:
                parsed_row = {
                    "month": month_date,
                    "region": region,
                    "target_sales": target_sales.quantize(Decimal("0.01")),
                }

        if row_key is not None and row_key not in seen_keys:
            seen_keys.add(row_key)

        if row_issues:
            result.issues.extend(row_issues)
            result.rejected_row_numbers.add(idx)
        elif parsed_row is not None:
            parsed_row["_row_number"] = idx
            parsed_row["_raw_row"] = dict(raw)
            result.valid_rows.append(parsed_row)

    return result

"""Formatting helpers for Indian currency grouping, numbers, dates, and safe CSV export."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal


def format_indian_number(value: float | int | Decimal | None, decimals: int = 0) -> str:
    """Format a number using Indian digit grouping (12,34,567)."""
    if value is None:
        return "0"

    num = float(value)
    negative = num < 0
    num = abs(num)

    if decimals > 0:
        formatted = f"{num:.{decimals}f}"
        int_part, dec_part = formatted.split(".")
    else:
        int_part = f"{round(num):d}"
        dec_part = ""

    if len(int_part) <= 3:
        grouped = int_part
    else:
        last_three = int_part[-3:]
        rest = int_part[:-3]
        parts: list[str] = []
        while len(rest) > 2:
            parts.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.append(rest)
        grouped = ",".join(reversed(parts)) + "," + last_three

    result = f"{grouped}.{dec_part}" if decimals > 0 else grouped
    return f"-{result}" if negative else result


def format_inr(value: float | int | Decimal | None, decimals: int = 0) -> str:
    """Format an amount in Indian Rupees with Indian digit grouping."""
    if value is None:
        return "INR 0"
    num = float(value)
    prefix = "-INR " if num < 0 else "INR "
    return prefix + format_indian_number(abs(num), decimals=decimals)


def format_inr_compact(value: float | int | Decimal | None) -> str:
    """Format large INR values using lakh (L) and crore (Cr) suffixes."""
    if value is None:
        return "INR 0"
    num = float(value)
    sign = "-" if num < 0 else ""
    abs_num = abs(num)
    if abs_num >= 1_00_00_000:
        return f"{sign}INR {abs_num / 1_00_00_000:.2f} Cr"
    if abs_num >= 1_00_000:
        return f"{sign}INR {abs_num / 1_00_000:.2f} L"
    return f"{sign}INR {format_indian_number(abs_num, decimals=0)}"


def format_date_display(value: date | datetime | str | None) -> str:
    """Format a date cleanly as DD MMM YYYY (e.g. 30 Nov 2026)."""
    if value is None:
        return "—"
    if isinstance(value, str):
        try:
            value = date.fromisoformat(value[:10])
        except ValueError:
            return value
    return value.strftime("%d %b %Y")


def escape_csv_cell(value: object) -> str:
    """Escape CSV cells starting with =, +, -, or @ to prevent spreadsheet formula injection."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@"):
        return "'" + text
    return text

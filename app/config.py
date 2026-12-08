"""Application configuration and domain thresholds."""

from __future__ import annotations

import hmac
import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

# Domain thresholds (per PRD.md and Rules.md)
STOCKOUT_RISK_DAYS: int = 7
AVG_DAILY_UNITS_WINDOW_DAYS: int = 28
OVERSTOCK_COVER_DAYS: int = 60
MAX_REJECTION_RATIO: float = 0.20
MAX_UPLOAD_BYTES: int = 5 * 1024 * 1024  # 5 MB

REGIONS: tuple[str, ...] = ("North", "South", "East", "West")
ALLOWED_FILE_TYPES: tuple[str, ...] = (
    "products",
    "stores",
    "sales",
    "inventory",
    "targets",
)


@dataclass(frozen=True)
class Settings:
    database_url: str
    upload_key: str
    port: int


def get_settings() -> Settings:
    """Read current settings from environment variables."""
    raw_url = os.getenv("DATABASE_URL", "").strip()
    if raw_url.startswith("postgres://"):
        raw_url = "postgresql+psycopg://" + raw_url[len("postgres://") :]
    elif raw_url.startswith("postgresql://") and "+psycopg" not in raw_url:
        raw_url = "postgresql+psycopg://" + raw_url[len("postgresql://") :]

    upload_key = os.getenv("UPLOAD_KEY", "").strip()
    port_str = os.getenv("PORT", "8000").strip()
    try:
        port = int(port_str)
    except ValueError:
        port = 8000

    return Settings(
        database_url=raw_url,
        upload_key=upload_key,
        port=port,
    )


def verify_upload_key(provided_key: str | None) -> bool:
    """Verify the upload key using constant-time comparison.

    If UPLOAD_KEY is not configured, database loading is disabled.
    """
    configured_key = get_settings().upload_key
    if not configured_key or not provided_key:
        return False
    return hmac.compare_digest(configured_key.encode("utf-8"), provided_key.strip().encode("utf-8"))

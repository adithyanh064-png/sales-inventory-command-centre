"""Shared Jinja2 template engine configuration and filters."""

from __future__ import annotations

from pathlib import Path

import jinja2
from fastapi.templating import Jinja2Templates

from app.formatting import (
    format_date_display,
    format_indian_number,
    format_inr,
    format_inr_compact,
)

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"

_jinja_env = jinja2.Environment(
    loader=jinja2.FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=jinja2.select_autoescape(["html", "xml"]),
)
_jinja_env.filters["inr"] = format_inr
_jinja_env.filters["inr_compact"] = format_inr_compact
_jinja_env.filters["in_num"] = format_indian_number
_jinja_env.filters["date_fmt"] = format_date_display

templates = Jinja2Templates(env=_jinja_env)


def is_htmx(request) -> bool:
    """Return True when the request was initiated by HTMX."""
    return request.headers.get("HX-Request", "").lower() == "true"

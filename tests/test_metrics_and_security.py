"""Unit tests for metric calculations, formatting, security checks, and web routes."""

from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient

from app.config import MAX_UPLOAD_BYTES, verify_upload_key
from app.formatting import escape_csv_cell, format_indian_number, format_inr, format_inr_compact
from app.main import app
from app.queries.filters import latest_complete_month_pair
from app.queries.inventory import classify_inventory_item


def test_latest_complete_month_pair() -> None:
    # End of November -> November vs October
    assert latest_complete_month_pair(date(2026, 11, 30)) == (date(2026, 11, 1), date(2026, 10, 1))
    # Mid-December -> November vs October
    assert latest_complete_month_pair(date(2026, 12, 7)) == (date(2026, 11, 1), date(2026, 10, 1))
    # Mid-January -> December vs November across year boundary
    assert latest_complete_month_pair(date(2026, 1, 15)) == (date(2025, 12, 1), date(2025, 11, 1))


def test_inventory_classification_metrics() -> None:
    # Out of stock
    oos = classify_inventory_item(stock_on_hand=0, stock_in_transit=0, reorder_point=30, units_28d=56)
    assert oos["status"] == "Out of stock"
    assert oos["is_low_stock"] is True
    assert oos["is_stockout_risk"] is True
    assert oos["avg_daily_units"] == 2.0

    # Stockout risk: (stock_on_hand + in_transit) / avg_daily < 7
    risk = classify_inventory_item(stock_on_hand=15, stock_in_transit=5, reorder_point=10, units_28d=112)
    # avg_daily = 4.0, effective cover = 20 / 4 = 5 days < 7
    assert risk["status"] == "Stockout risk"
    assert risk["is_stockout_risk"] is True
    assert risk["is_low_stock"] is False

    # Low stock (above 7 days cover with in-transit, below reorder_point)
    low = classify_inventory_item(stock_on_hand=20, stock_in_transit=40, reorder_point=30, units_28d=56)
    assert low["status"] == "Low stock"
    assert low["is_low_stock"] is True
    assert low["is_stockout_risk"] is False

    # Overstock: > 60 days cover
    over = classify_inventory_item(stock_on_hand=150, stock_in_transit=0, reorder_point=20, units_28d=28)
    assert over["status"] == "Overstock"
    assert over["is_overstock"] is True

    # Overstock with no recent sales
    dormant = classify_inventory_item(stock_on_hand=40, stock_in_transit=0, reorder_point=20, units_28d=0)
    assert dormant["status"] == "Overstock"
    assert dormant["stock_cover_days"] is None
    assert dormant["is_stockout_risk"] is False
    assert dormant["is_overstock"] is True


def test_indian_formatting_and_csv_escaping() -> None:
    assert format_indian_number(1234567) == "12,34,567"
    assert format_inr(1234567.5, decimals=2) == "INR 12,34,567.50"
    assert format_inr_compact(24500000) == "INR 2.45 Cr"
    assert format_inr_compact(350000) == "INR 3.50 L"

    assert escape_csv_cell("=CMD()") == "'=CMD()"
    assert escape_csv_cell("+123") == "'+123"
    assert escape_csv_cell("-45") == "'-45"
    assert escape_csv_cell("@SUM(A1)") == "'@SUM(A1)"
    assert escape_csv_cell("Nimbu Fizz") == "Nimbu Fizz"


def test_upload_key_verification(monkeypatch) -> None:
    monkeypatch.setenv("UPLOAD_KEY", "secret-key-123")
    assert verify_upload_key("secret-key-123") is True
    assert verify_upload_key("wrong-key") is False
    assert verify_upload_key("") is False

    monkeypatch.setenv("UPLOAD_KEY", "")
    assert verify_upload_key("secret-key-123") is False


def test_http_health_and_upload_guards(monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("UPLOAD_KEY", "secret-key-123")
    client = TestClient(app)

    # Health check must succeed without DB
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}

    # Sample errors CSV download: 1 header + 20 data rows = 21 lines
    sample_resp = client.get("/upload/sample-errors.csv")
    assert sample_resp.status_code == 200
    lines = [ln for ln in sample_resp.text.splitlines() if ln.strip()]
    assert len(lines) == 21

    # Wrong file type rejected
    bad_ext = client.post(
        "/upload",
        data={"file_type": "sales", "action": "check"},
        files={"csv_file": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 200
    assert "Wrong file type" in bad_ext.text

    # Oversized (> 5 MB) rejected
    oversized = client.post(
        "/upload",
        data={"file_type": "sales", "action": "check"},
        files={"csv_file": ("big.csv", b"a" * (MAX_UPLOAD_BYTES + 10), "text/csv")},
    )
    assert oversized.status_code == 200
    assert "5 MB limit" in oversized.text

    # Wrong upload key rejected
    bad_key = client.post(
        "/upload",
        data={"file_type": "sales", "action": "load", "upload_key": "wrong"},
        files={"csv_file": ("small.csv", b"transaction_id,sale_date\n", "text/csv")},
    )
    assert bad_key.status_code == 200
    assert "Wrong upload key" in bad_key.text

    # Static assets resolve
    for asset in ("/static/tokens.css", "/static/app.css", "/static/charts.js"):
        asset_resp = client.get(asset)
        assert asset_resp.status_code == 200

    # Pages handle unconfigured DB gracefully with plain message and 200 OK
    for path in ("/", "/inventory", "/regions", "/quality"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert "Database unavailable" in resp.text

    # HTMX partial returns fragment without full HTML shell
    htmx_resp = client.get("/", headers={"HX-Request": "true"})
    assert htmx_resp.status_code == 200
    assert "<!DOCTYPE html>" not in htmx_resp.text
    assert "Database unavailable" in htmx_resp.text

    # 404 renders friendly error page
    not_found = client.get("/nonexistent-page")
    assert not_found.status_code == 404
    assert "Page not found" in not_found.text

"""Stage 6 UI/UX verification: asset integrity, palette, zero fake data, limitations, DB intact."""

from __future__ import annotations

import hashlib
import re
import sqlite3
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
DB_PATH = ROOT / "database" / "workshop_forecaster.db"
IMS_ZIP = ROOT / "datasets" / "raw" / "nasa_ims" / "IMS.zip"

HTML_PAGES = [
    FRONTEND / "index.html",
    FRONTEND / "pages" / "dashboard.html",
    FRONTEND / "pages" / "datasets.html",
    FRONTEND / "pages" / "predict.html",
    FRONTEND / "pages" / "analytics.html",
    FRONTEND / "pages" / "inspections.html",
    FRONTEND / "pages" / "reports.html",
]


def test_all_seven_pages_exist_and_are_responsive() -> None:
    for p in HTML_PAGES:
        assert p.is_file(), f"Missing page: {p}"
        html = p.read_text(encoding="utf-8")
        assert 'name="viewport"' in html, f"Missing responsive viewport in {p.name}"
        assert "<main" in html and "</main>" in html
        assert "<footer" in html and "</footer>" in html
        assert "<!DOCTYPE html>" in html


def test_all_local_css_js_links_resolve_on_disk() -> None:
    ref_re = re.compile(r'(?:href|src)="([^"]+)"')
    for p in HTML_PAGES:
        html = p.read_text(encoding="utf-8")
        for ref in ref_re.findall(html):
            if ref.startswith(("http://", "https://", "#", "mailto:")):
                continue
            target = (p.parent / ref).resolve()
            assert target.is_file(), f"Broken local reference '{ref}' in {p.name} -> {target}"


def test_industrial_design_palette_defined() -> None:
    tokens = (FRONTEND / "assets" / "css" / "tokens.css").read_text(encoding="utf-8").upper()
    for hex_code in ("#101B2D", "#246BCE", "#64748B", "#F8FAFC", "#F4B740", "#DC4545", "#27976A"):
        assert hex_code in tokens, f"Missing design token {hex_code}"


def test_zero_fake_mock_or_random_data_in_frontend() -> None:
    forbidden = (
        "math.random",
        "mockdata",
        "fakedata",
        "dummydata",
        "lorem ipsum",
        "john doe",
        "jane doe",
        "sample technician",
    )
    for f in FRONTEND.rglob("*"):
        if not f.is_file() or f.suffix.lower() not in (".html", ".css", ".js"):
            continue
        text = f.read_text(encoding="utf-8").lower()
        for pat in forbidden:
            assert pat not in text, f"Forbidden fake/mock pattern '{pat}' found in {f}"


def test_xss_escaping_and_stage5_limitations_present() -> None:
    ui_js = (FRONTEND / "assets" / "js" / "ui.js").read_text(encoding="utf-8")
    assert "function escapeHtml" in ui_js

    landing = (FRONTEND / "index.html").read_text(encoding="utf-8")
    for fact in ("9,464", "46,480", "0.6284", "0.5294", "0.82", "191.68", "257.83", "341.27", "291.97", "HTTP 503"):
        assert fact in landing, f"Verified fact missing from landing page: {fact}"

    inspections = (FRONTEND / "pages" / "inspections.html").read_text(encoding="utf-8")
    assert "user-entered scheduling assumptions" in inspections.lower()
    assert "zero fabricated maintenance records" in inspections.lower()

    dashboard = (FRONTEND / "pages" / "dashboard.html").read_text(encoding="utf-8")
    assert "shared-shaft vibration coupling" in dashboard.lower()


def test_database_and_raw_archive_remain_unchanged() -> None:
    conn = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    assert conn.execute("PRAGMA integrity_check;").fetchall() == [("ok",)]
    assert conn.execute("PRAGMA foreign_key_check;").fetchall() == []
    assert conn.execute("SELECT COUNT(*) FROM raw_snapshots").fetchone()[0] == 9464
    assert conn.execute("SELECT COUNT(*) FROM sensor_measurements").fetchone()[0] == 46480
    assert conn.execute("SELECT COUNT(*) FROM extracted_features").fetchone()[0] == 46480
    assert conn.execute("SELECT COUNT(*) FROM model_versions").fetchone()[0] == 4
    assert conn.execute("SELECT COUNT(*) FROM experiments").fetchone()[0] == 16
    assert conn.execute("SELECT COUNT(*) FROM predictions").fetchone()[0] == 12
    conn.close()

    h = hashlib.sha256()
    with IMS_ZIP.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
    assert h.hexdigest() == "6cb42c263b0281c725abf99f4b9fcf49915c949f31dbd2333877dc2e06ce9ec2"

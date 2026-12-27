"""Stage 8 production deployment readiness, security headers, and migration validation tests."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
SCRIPTS_DIR = ROOT / "database" / "scripts"
for p in (str(BACKEND_DIR), str(SCRIPTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app import create_app
import migrate_sqlite_to_postgres


def test_production_app_security_headers_and_hsts() -> None:
    app = create_app("production")
    assert app.config["ENV"] == "production"
    assert app.config["DEBUG"] is False
    with app.test_client() as client:
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.headers.get("Strict-Transport-Security") == "max-age=31536000; includeSubDomains"
        assert r.headers.get("X-Content-Type-Options") == "nosniff"
        assert r.headers.get("X-Frame-Options") == "SAMEORIGIN"
        assert r.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
        assert "default-src 'self'" in (r.headers.get("Content-Security-Policy") or "")


def test_development_app_omits_hsts() -> None:
    app = create_app("development")
    assert app.config["ENV"] == "development"
    with app.test_client() as client:
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.headers.get("Strict-Transport-Security") is None


def test_render_blueprint_and_python_version_files() -> None:
    py_ver = (ROOT / ".python-version").read_text(encoding="utf-8").strip()
    assert py_ver.startswith("3.12")

    render_yaml = (ROOT / "render.yaml").read_text(encoding="utf-8")
    for expected in (
        "app:create_app('production')",
        "healthCheckPath: /api/health",
        "CORS_ALLOWED_ORIGINS",
        "DATABASE_URL",
        "PYTHON_VERSION",
    ):
        assert expected in render_yaml, f"render.yaml missing {expected}"


def test_migration_script_rejects_non_postgres_target() -> None:
    with pytest.raises(ValueError):
        migrate_sqlite_to_postgres.migrate_sqlite_to_postgres("sqlite:///should_fail.db")


def test_model_artifacts_fit_github_file_size_limit() -> None:
    max_bytes = 50 * 1024 * 1024  # well under GitHub 100 MB limit
    for p in (ROOT / "models").glob("*.joblib"):
        assert p.stat().st_size < max_bytes, f"Model file too large for GitHub: {p}"

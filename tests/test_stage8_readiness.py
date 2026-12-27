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


def test_vercel_entrypoint_and_config_valid() -> None:
    import importlib.util
    import json

    vercel_json_path = ROOT / "vercel.json"
    assert vercel_json_path.is_file()
    cfg = json.loads(vercel_json_path.read_text(encoding="utf-8"))
    assert "api/index.py" in cfg.get("functions", {})
    # Native Vercel Flask preset routes directly to api/index.py preserving PATH_INFO
    # (adding a catch-all rewrite to /api/index overwrites PATH_INFO to /api/index and causes 404s).
    assert not any(r.get("destination") == "/api/index" for r in cfg.get("rewrites", []))

    vercelignore = (ROOT / ".vercelignore").read_text(encoding="utf-8")
    for excluded in ("datasets/", "database/backups/", "database/*.db", ".env"):
        assert excluded in vercelignore, f".vercelignore missing {excluded}"

    entry_path = ROOT / "api" / "index.py"
    assert entry_path.is_file()
    spec = importlib.util.spec_from_file_location("vercel_api_index", entry_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert hasattr(mod, "app")

    with mod.app.test_client() as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/").status_code == 200
        assert client.get("/pages/dashboard.html").status_code == 200
        assert client.get("/assets/js/config.js").status_code == 200
        r = client.get("/api/health")
        assert r.headers.get("Strict-Transport-Security") == "max-age=31536000; includeSubDomains"
        assert "default-src 'self'" in (r.headers.get("Content-Security-Policy") or "")


def test_postgres_portable_check_constraint() -> None:
    from app.models import Dataset

    checks = [c for c in Dataset.__table__.constraints if c.name == "ck_datasets_no_synthetic"]
    assert len(checks) == 1
    assert "NOT is_synthetic" in str(checks[0].sqltext)


"""Stage 1 verification tests: project structure, config safety, and zero synthetic data."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

REQUIRED_DIRS = [
    "frontend",
    "frontend/assets/css",
    "frontend/assets/js",
    "frontend/assets/images",
    "frontend/pages",
    "backend",
    "backend/app",
    "backend/app/api",
    "backend/app/services",
    "backend/app/ml",
    "backend/app/utils",
    "database",
    "database/migrations",
    "database/scripts",
    "datasets/raw",
    "datasets/processed",
    "models",
    "notebooks",
    "reports",
    "reports/exports",
    "tests",
    "documentation",
]

REQUIRED_FILES = [
    "README.md",
    ".gitignore",
    ".env.example",
    "requirements.txt",
    "render.yaml",
    "documentation/ARCHITECTURE.md",
    "documentation/DATA_PROVENANCE_POLICY.md",
    "backend/app/config.py",
]


def test_required_directories_exist() -> None:
    missing = [rel for rel in REQUIRED_DIRS if not (ROOT / rel).is_dir()]
    assert not missing, f"Missing required directories: {missing}"


def test_required_files_exist_and_non_empty() -> None:
    for rel in REQUIRED_FILES:
        path = ROOT / rel
        assert path.is_file(), f"Missing required file: {rel}"
        assert path.stat().st_size > 0, f"File is unexpectedly empty: {rel}"


def test_no_unverified_or_synthetic_data_files_present() -> None:
    """In Stage 1, raw and processed dataset folders must contain no data files."""
    allowed_names = {"README.md", ".gitkeep"}
    for folder in ("datasets/raw", "datasets/processed"):
        entries = {p.name for p in (ROOT / folder).iterdir()}
        unexpected = entries - allowed_names
        assert not unexpected, f"Unexpected data files found in {folder}: {sorted(unexpected)}"


def test_config_security_and_url_normalization() -> None:
    from app.config import Config, ProductionConfig, TestingConfig, _normalize_database_url, get_config

    assert Config.DATA_POLICY == "REAL_WORLD_PUBLIC_DATA_ONLY"
    assert Config.SECRET_KEY is None, "SECRET_KEY must not be hardcoded"
    assert Config.ALLOWED_UPLOAD_EXTENSIONS == frozenset({".csv"})
    assert Config.MAX_CONTENT_LENGTH == Config.MAX_UPLOAD_MB * 1024 * 1024

    assert _normalize_database_url("postgres://user:pass@host:5432/db").startswith("postgresql://")
    sqlite_norm = _normalize_database_url("sqlite:///database/workshop_forecaster.db")
    assert sqlite_norm.startswith("sqlite:///")
    assert "workshop_forecaster.db" in sqlite_norm

    assert get_config("testing") is TestingConfig
    assert get_config("production") is ProductionConfig
    assert get_config("unknown_env") is ProductionConfig


def test_gitignore_protects_secrets_and_raw_data() -> None:
    content = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for pattern in (".env", "*.db", "*.sqlite", "datasets/raw/*", "reports/exports/*"):
        assert pattern in content, f".gitignore missing required rule: {pattern}"

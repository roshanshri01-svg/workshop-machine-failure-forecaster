"""Application configuration driven by environment variables.

Enforces safe defaults for local SQLite development and PostgreSQL production,
strict upload limits, and zero hardcoded secrets.
"""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]


def _normalize_database_url(raw_url: str) -> str:
    """Normalize legacy postgres:// URLs, enforce psycopg2 driver, and resolve relative SQLite paths."""
    if raw_url.startswith("postgres://"):
        raw_url = raw_url.replace("postgres://", "postgresql://", 1)
    if raw_url.startswith("postgresql://"):
        return raw_url.replace("postgresql://", "postgresql+psycopg2://", 1)
    if raw_url.startswith("sqlite:///") and not raw_url.startswith("sqlite:////"):
        rel_path = raw_url.removeprefix("sqlite:///")
        if rel_path and not Path(rel_path).is_absolute():
            return f"sqlite:///{(BASE_DIR / rel_path).as_posix()}"
    return raw_url


class Config:
    """Base configuration shared across environments."""

    APP_NAME: str = "Workshop Machine Failure Forecaster"
    ENV: str = os.getenv("FLASK_ENV", "development")
    DEBUG: bool = False
    TESTING: bool = False

    SECRET_KEY: str | None = os.getenv("SECRET_KEY")

    MAX_UPLOAD_MB: int = int(os.getenv("MAX_UPLOAD_MB", "10"))
    MAX_CONTENT_LENGTH: int = MAX_UPLOAD_MB * 1024 * 1024
    ALLOWED_UPLOAD_EXTENSIONS: frozenset[str] = frozenset({".csv"})

    SQLALCHEMY_DATABASE_URI: str = _normalize_database_url(
        os.getenv("DATABASE_URL", "sqlite:///database/workshop_forecaster.db")
    )
    CORS_ALLOWED_ORIGINS: str = os.getenv("CORS_ALLOWED_ORIGINS", "*")

    RAW_DATA_DIR: Path = BASE_DIR / os.getenv("RAW_DATA_DIR", "datasets/raw")
    PROCESSED_DATA_DIR: Path = BASE_DIR / os.getenv("PROCESSED_DATA_DIR", "datasets/processed")
    MODELS_DIR: Path = BASE_DIR / os.getenv("MODELS_DIR", "models")
    REPORTS_EXPORT_DIR: Path = BASE_DIR / os.getenv("REPORTS_EXPORT_DIR", "reports/exports")

    DATA_POLICY: str = "REAL_WORLD_PUBLIC_DATA_ONLY"


class DevelopmentConfig(Config):
    ENV: str = "development"
    DEBUG: bool = True


class TestingConfig(Config):
    ENV: str = "testing"
    TESTING: bool = True
    SQLALCHEMY_DATABASE_URI: str = "sqlite:///:memory:"


class ProductionConfig(Config):
    ENV: str = "production"
    DEBUG: bool = False


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def get_config(env_name: str | None = None) -> type[Config]:
    """Return configuration class for the requested environment."""
    key = (env_name or os.getenv("FLASK_ENV", "development")).lower()
    return CONFIG_MAP.get(key, ProductionConfig)

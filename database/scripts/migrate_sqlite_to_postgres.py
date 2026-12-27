"""Idempotent SQLite -> PostgreSQL migration & verification script (Stage 8).

Copies ONLY authentic verified records from local database/workshop_forecaster.db
to the target PostgreSQL DATABASE_URL, preserves exact primary/foreign keys and
provenance, resets PostgreSQL SERIAL sequences, and verifies exact row counts.

Usage:
    $env:DATABASE_URL="postgresql://user:pass@host:5432/dbname"
    python database/scripts/migrate_sqlite_to_postgres.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from sqlalchemy import create_engine, func, insert, select, text

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import _normalize_database_url
from app.db import Base, create_db_engine
from app.models import (
    Dataset,
    Experiment,
    ExtractedFeature,
    IngestionLog,
    InspectionRecommendation,
    Machine,
    ModelVersion,
    Prediction,
    RawSnapshot,
    RawWaveformSample,
    SensorMeasurement,
    TestRun,
)

# Strict parent-before-child ordering for foreign key integrity
MIGRATION_MODELS = [
    Dataset,
    TestRun,
    Machine,
    RawSnapshot,
    SensorMeasurement,
    RawWaveformSample,
    ExtractedFeature,
    ModelVersion,
    Experiment,
    Prediction,
    InspectionRecommendation,
    IngestionLog,
]

DEFAULT_SQLITE_URL = f"sqlite:///{(ROOT / 'database' / 'workshop_forecaster.db').as_posix()}"


def migrate_sqlite_to_postgres(
    target_url: str,
    source_url: str = DEFAULT_SQLITE_URL,
    batch_size: int = 1000,
) -> dict[str, dict[str, int]]:
    norm_target = _normalize_database_url(target_url)
    if not norm_target.startswith(("postgresql://", "postgresql+psycopg2://")):
        raise ValueError("Target DATABASE_URL must start with postgresql:// (or postgres://).")

    src_engine = create_db_engine(source_url)
    dst_engine = create_engine(norm_target, future=True, pool_pre_ping=True)

    Base.metadata.create_all(bind=dst_engine)

    report: dict[str, dict[str, int]] = {}
    with src_engine.connect() as src_conn, dst_engine.begin() as dst_conn:
        for model in MIGRATION_MODELS:
            tbl = model.__table__
            src_count = int(src_conn.execute(select(func.count()).select_from(tbl)).scalar_one())
            dst_existing = int(dst_conn.execute(select(func.count()).select_from(tbl)).scalar_one())

            if dst_existing == src_count:
                print(f"[SKIP] {tbl.name}: target already has exact count ({dst_existing:,}).")
                report[tbl.name] = {"source": src_count, "target": dst_existing, "inserted": 0}
                continue

            if dst_existing > 0:
                raise RuntimeError(
                    f"Target table '{tbl.name}' partially populated ({dst_existing} vs source {src_count}). "
                    "Aborting to prevent partial/duplicate data."
                )

            inserted = 0
            if src_count > 0:
                result = src_conn.execute(select(tbl).order_by(tbl.c.id.asc()))
                while True:
                    rows = result.fetchmany(batch_size)
                    if not rows:
                        break
                    payload = [dict(r._mapping) for r in rows]
                    dst_conn.execute(insert(tbl), payload)
                    inserted += len(payload)

                # Synchronize PostgreSQL sequence to max(id)
                dst_conn.execute(
                    text(
                        f"SELECT setval(pg_get_serial_sequence('{tbl.name}', 'id'), "
                        f"COALESCE((SELECT MAX(id) FROM {tbl.name}), 1), true);"
                    )
                )

            dst_after = int(dst_conn.execute(select(func.count()).select_from(tbl)).scalar_one())
            if dst_after != src_count:
                raise RuntimeError(f"Count mismatch on '{tbl.name}': source={src_count}, target={dst_after}")

            print(f"[OK] {tbl.name}: migrated {inserted:,} rows (verified {dst_after:,}).")
            report[tbl.name] = {"source": src_count, "target": dst_after, "inserted": inserted}

    src_engine.dispose()
    dst_engine.dispose()
    return report


def main() -> int:
    target = os.getenv("DATABASE_URL")
    if not target:
        print("[ERROR] Set DATABASE_URL environment variable to your PostgreSQL connection string.", file=sys.stderr)
        return 2
    migrate_sqlite_to_postgres(target)
    print("[DONE] PostgreSQL migration & exact row-count verification succeeded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

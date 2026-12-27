"""Stage 3 database schema, integrity constraint, and parser verification tests."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
SCRIPTS_DIR = ROOT / "database" / "scripts"
for p in (str(BACKEND_DIR), str(SCRIPTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.db import Base, create_db_engine, create_session_factory, session_scope
from app.models import Dataset, Machine, RawSnapshot, SensorMeasurement, TestRun
import ingest_nasa_ims


EXPECTED_TABLES = {
    "datasets",
    "test_runs",
    "machines",
    "raw_snapshots",
    "sensor_measurements",
    "raw_waveform_samples",
    "extracted_features",
    "model_versions",
    "experiments",
    "predictions",
    "inspection_recommendations",
    "ingestion_logs",
}


@pytest.fixture()
def db_session_factory():
    engine = create_db_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    factory = create_session_factory(engine)
    yield engine, factory
    engine.dispose()


def test_all_expected_tables_created(db_session_factory) -> None:
    engine, _ = db_session_factory
    actual = set(inspect(engine).get_table_names())
    missing = EXPECTED_TABLES - actual
    assert not missing, f"Missing schema tables: {sorted(missing)}"


def test_check_constraints_block_synthetic_datasets(db_session_factory) -> None:
    _, factory = db_session_factory
    with pytest.raises(IntegrityError):
        with session_scope(factory) as s:
            s.add(
                Dataset(
                    dataset_key="bad_synth",
                    name="Forbidden Synthetic",
                    data_origin="synthetic",
                    is_synthetic=False,
                    status="active",
                    license_name="none",
                    citation="none",
                    environment_type="fake",
                    damage_classification="fake",
                )
            )

    with pytest.raises(IntegrityError):
        with session_scope(factory) as s:
            s.add(
                Dataset(
                    dataset_key="bad_flag",
                    name="Forbidden Flag",
                    data_origin="authentic_public_dataset",
                    is_synthetic=True,
                    status="active",
                    license_name="none",
                    citation="none",
                    environment_type="fake",
                    damage_classification="fake",
                )
            )


def test_foreign_key_and_unique_constraints_enforced(db_session_factory) -> None:
    _, factory = db_session_factory
    # Orphan TestRun pointing to missing dataset_id must fail
    with pytest.raises(IntegrityError):
        with session_scope(factory) as s:
            s.add(
                TestRun(
                    dataset_id=99999,
                    run_code="ORPHAN",
                    display_name="Orphan Run",
                    archive_filename="none.rar",
                    channel_count=4,
                )
            )

    # Duplicate dataset_key must fail
    with session_scope(factory) as s:
        s.add(
            Dataset(
                dataset_key="dup_key",
                name="Test DS",
                data_origin="authentic_public_dataset",
                is_synthetic=False,
                status="active",
                license_name="research",
                citation="test citation",
                environment_type="lab",
                damage_classification="wear",
            )
        )
    with pytest.raises(IntegrityError):
        with session_scope(factory) as s:
            s.add(
                Dataset(
                    dataset_key="dup_key",
                    name="Duplicate DS",
                    data_origin="authentic_public_dataset",
                    is_synthetic=False,
                    status="active",
                    license_name="research",
                    citation="test citation",
                    environment_type="lab",
                    damage_classification="wear",
                )
            )


def test_snapshot_parser_preserves_missing_as_null_counts(tmp_path: Path) -> None:
    sample_file = tmp_path / "2004.02.12.10.32.39"
    sample_file.write_text(
        "-0.049\t-0.071\tNaN\t-0.010\n"
        "0.051\t\t0.100\tbad_val\n"
        "-0.002\t0.020\t0.200\t0.030\n",
        encoding="ascii",
    )
    parsed = ingest_nasa_ims.parse_snapshot_file(sample_file, expected_channels=4)
    assert parsed["row_count"] == 3
    assert parsed["missing_value_count"] == 3  # NaN, blank, bad_val
    assert parsed["parse_error_count"] == 1    # bad_val only
    assert parsed["first_raw_line"] == "-0.049\t-0.071\tNaN\t-0.010"
    assert parsed["channels"][0]["sample_count"] == 3
    assert parsed["channels"][0]["first_raw_value"] == pytest.approx(-0.049)
    assert parsed["channels"][1]["null_count"] == 1
    assert parsed["channels"][2]["sample_count"] == 2
    assert parsed["channels"][3]["null_count"] == 1
    assert len(parsed["file_sha256"]) == 64


def test_parse_ims_timestamp() -> None:
    ts = ingest_nasa_ims.parse_ims_timestamp("2004.03.04.09.27.46")
    assert ts is not None
    assert (ts.year, ts.month, ts.day, ts.hour, ts.minute, ts.second) == (2004, 3, 4, 9, 27, 46)
    assert ingest_nasa_ims.parse_ims_timestamp("README.txt") is None


def test_ddl_sql_file_matches_schema_tables() -> None:
    sql_path = ROOT / "database" / "migrations" / "001_initial_schema.sql"
    assert sql_path.is_file()
    sql_text = sql_path.read_text(encoding="utf-8")
    for tbl in EXPECTED_TABLES:
        assert f"CREATE TABLE IF NOT EXISTS {tbl}" in sql_text, f"Missing DDL for table {tbl}"
    assert "CHECK (is_synthetic = 0)" in sql_text

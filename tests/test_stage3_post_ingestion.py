"""Stage 3 post-ingestion integrity, provenance, and raw-archive cross-check tests.

Verifies the live production SQLite database (database/workshop_forecaster.db)
after authentic NASA IMS ingestion.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "database" / "workshop_forecaster.db"
IMS_ZIP = ROOT / "datasets" / "raw" / "nasa_ims" / "IMS.zip"
MANIFEST_PATH = ROOT / "datasets" / "raw" / "dataset_manifest.json"


@pytest.fixture(scope="module")
def db_conn():
    assert DB_PATH.is_file(), f"Production database missing: {DB_PATH}"
    conn = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    conn.execute("PRAGMA foreign_keys=ON;")
    yield conn
    conn.close()


def test_sqlite_integrity_and_foreign_keys(db_conn: sqlite3.Connection) -> None:
    integrity = db_conn.execute("PRAGMA integrity_check;").fetchall()
    assert integrity == [("ok",)], f"SQLite integrity check failed: {integrity}"

    fk_issues = db_conn.execute("PRAGMA foreign_key_check;").fetchall()
    assert fk_issues == [], f"Foreign key violations detected: {fk_issues}"


def test_exact_table_row_counts(db_conn: sqlite3.Connection) -> None:
    expected = {
        "datasets": 3,
        "test_runs": 3,
        "machines": 12,
        "raw_snapshots": 9464,
        "sensor_measurements": 46480,
        "raw_waveform_samples": 0,
        "extracted_features": 0,
        "model_versions": 0,
        "experiments": 0,
        "predictions": 0,
        "inspection_recommendations": 0,
    }
    for tbl, exp_count in expected.items():
        actual = db_conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        assert actual == exp_count, f"{tbl}: expected {exp_count}, got {actual}"

    log_count = db_conn.execute("SELECT COUNT(*) FROM ingestion_logs WHERE status='completed'").fetchone()[0]
    assert log_count >= 1, "Expected at least one completed ingestion_logs audit record"


def test_per_run_snapshot_and_channel_counts(db_conn: sqlite3.Connection) -> None:
    rows = db_conn.execute(
        """
        SELECT tr.run_code,
               COUNT(DISTINCT rs.id) AS snap_cnt,
               COUNT(sm.id) AS meas_cnt,
               MIN(rs.sequence_index) AS min_seq,
               MAX(rs.sequence_index) AS max_seq,
               MIN(rs.row_count) AS min_rows,
               MAX(rs.row_count) AS max_rows
        FROM test_runs tr
        JOIN raw_snapshots rs ON rs.test_run_id = tr.id
        JOIN sensor_measurements sm ON sm.snapshot_id = rs.id
        GROUP BY tr.run_code
        ORDER BY tr.run_code
        """
    ).fetchall()

    expected = {
        "IMS_SET_1": (2156, 17248, 0, 2155, 20480, 20480),
        "IMS_SET_2": (984, 3936, 0, 983, 20480, 20480),
        "IMS_SET_3": (6324, 25296, 0, 6323, 20480, 20480),
    }
    assert len(rows) == 3
    for row in rows:
        code = row[0]
        assert row[1:] == expected[code], f"{code} mismatch: got {row[1:]}, expected {expected[code]}"


def test_zero_synthetic_and_no_pending_dataset_leakage(db_conn: sqlite3.Connection) -> None:
    bad_synth = db_conn.execute(
        "SELECT COUNT(*) FROM datasets WHERE is_synthetic != 0 OR data_origin NOT IN ('authentic_public_dataset', 'validated_user_upload')"
    ).fetchone()[0]
    assert bad_synth == 0

    for pending_key, expected_status in (
        ("femto_pronostia", "hold_security_review"),
        ("paderborn_kat", "registered_pending_upstream"),
    ):
        row = db_conn.execute(
            """
            SELECT d.status,
                   COUNT(DISTINCT tr.id),
                   COUNT(DISTINCT m.id)
            FROM datasets d
            LEFT JOIN test_runs tr ON tr.dataset_id = d.id
            LEFT JOIN machines m ON m.dataset_id = d.id
            WHERE d.dataset_key = ?
            GROUP BY d.id
            """,
            (pending_key,),
        ).fetchone()
        assert row is not None, f"Missing metadata row for {pending_key}"
        assert row == (expected_status, 0, 0), f"Unexpected leakage for {pending_key}: {row}"


def test_missing_parse_audit_and_structural_nulls(db_conn: sqlite3.Connection) -> None:
    missing, parse_errs = db_conn.execute(
        "SELECT SUM(missing_value_count), SUM(parse_error_count) FROM raw_snapshots"
    ).fetchone()
    assert missing == 0, f"Expected 0 missing accelerometer values, got {missing}"
    assert parse_errs == 0, f"Expected 0 parse errors, got {parse_errs}"

    temp_nonnull, curr_nonnull = db_conn.execute(
        "SELECT COUNT(temperature_c), COUNT(motor_current_a) FROM sensor_measurements"
    ).fetchone()
    assert temp_nonnull == 0, "temperature_c must remain NULL for NASA IMS"
    assert curr_nonnull == 0, "motor_current_a must remain NULL for NASA IMS"

    null_units = db_conn.execute(
        "SELECT COUNT(*) FROM sensor_measurements WHERE measurement_unit != 'g' OR measurement_unit IS NULL"
    ).fetchone()[0]
    assert null_units == 0


def test_documented_bearing_failures_match_official_pdf(db_conn: sqlite3.Connection) -> None:
    rows = db_conn.execute(
        "SELECT machine_code, damage_type, failure_documented FROM machines WHERE failure_documented = 1 ORDER BY machine_code"
    ).fetchall()
    assert rows == [
        ("IMS-S1-B3", "inner_race_defect", 1),
        ("IMS-S1-B4", "roller_element_defect", 1),
        ("IMS-S2-B1", "outer_race_failure", 1),
        ("IMS-S3-B3", "outer_race_failure", 1),
    ]


def test_raw_snapshot_traceability_byte_for_byte_sample(db_conn: sqlite3.Connection) -> None:
    """Cross-check DB provenance fields directly against unmodified original .rar members."""
    for run_code in ("IMS_SET_1", "IMS_SET_2", "IMS_SET_3"):
        row = db_conn.execute(
            """
            SELECT rs.id, rs.source_archive_path, rs.source_member_path, rs.file_size_bytes,
                   rs.file_sha256, rs.row_count, rs.first_raw_line, rs.last_raw_line
            FROM raw_snapshots rs
            JOIN test_runs tr ON tr.id = rs.test_run_id
            WHERE tr.run_code = ? AND rs.sequence_index = 0
            """,
            (run_code,),
        ).fetchone()
        assert row is not None
        snap_id, arch_rel, member, size_b, sha_hex, row_cnt, first_ln, last_ln = row
        raw = subprocess.run(
            ["tar", "-xOf", str(ROOT / arch_rel), member],
            capture_output=True,
            check=True,
        ).stdout
        actual_sha = hashlib.sha256(raw).hexdigest()
        lines = [ln.strip() for ln in raw.decode("ascii").splitlines() if ln.strip()]
        assert len(raw) == size_b
        assert actual_sha == sha_hex
        assert len(lines) == row_cnt == 20480
        assert lines[0] == first_ln
        assert lines[-1] == last_ln

        ch1_first = db_conn.execute(
            "SELECT first_raw_value FROM sensor_measurements WHERE snapshot_id = ? AND channel_number = 1",
            (snap_id,),
        ).fetchone()[0]
        assert ch1_first == pytest.approx(float(lines[0].split("\t")[0]))


def test_original_ims_zip_sha256_unchanged() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    expected = manifest["datasets"]["nasa_ims"]["checksums"]["sha256"]
    h = hashlib.sha256()
    with IMS_ZIP.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
    assert h.hexdigest() == expected, "IMS.zip SHA-256 changed!"

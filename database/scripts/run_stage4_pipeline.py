"""Stage 4 end-to-end authentic NASA IMS preprocessing & feature extraction pipeline.

Phases executed:
- Phase 2: Database & raw archive validation (writes stage4_raw_validation_v1.json)
- Phase 4 & 5: Vectorized NumPy/SciPy waveform & FFT feature extraction from unmodified
  raw archives (cross-checked against Stage 3 DB rms/mean/sha256!)
- Phase 3: Non-destructive cleaning & anomaly flags + strictly causal rolling/baseline features
- Phase 8: Idempotent insertion into extracted_features (preprocessing_version='ims_v1.0')
  and CSV export to datasets/processed/nasa_ims_features_v1.csv

NEVER modifies original raw files or existing raw_snapshots / sensor_measurements rows.
ZERO synthetic, simulated, or fabricated data.
"""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select

from app.config import Config
from app.db import create_db_engine, create_session_factory, session_scope
from app.ml.feature_extraction import (
    DEFAULT_FS_HZ,
    PREPROCESSING_VERSION,
    add_causal_temporal_features,
    extract_waveform_features,
)
from app.models import ExtractedFeature, SensorMeasurement

DB_PATH = ROOT / "database" / "workshop_forecaster.db"
MANIFEST_PATH = ROOT / "datasets" / "raw" / "dataset_manifest.json"
IMS_ZIP = ROOT / "datasets" / "raw" / "nasa_ims" / "IMS.zip"
PROCESSED_DIR = ROOT / "datasets" / "processed"
FEATURES_CSV = PROCESSED_DIR / "nasa_ims_features_v1.csv"
RAW_VAL_JSON = PROCESSED_DIR / "stage4_raw_validation_v1.json"
CLEANING_JSON = PROCESSED_DIR / "stage4_cleaning_audit_v1.json"


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def run_phase2_validation() -> dict[str, Any]:
    """Validate SQLite counts, FKs, pending isolation, and raw IMS.zip SHA-256."""
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    expected_sha = manifest["datasets"]["nasa_ims"]["checksums"]["sha256"]
    actual_sha = compute_sha256(IMS_ZIP)
    if actual_sha != expected_sha:
        raise RuntimeError(f"IMS.zip SHA-256 mismatch! expected={expected_sha} actual={actual_sha}")

    conn = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    conn.execute("PRAGMA foreign_keys=ON;")
    integrity = conn.execute("PRAGMA integrity_check;").fetchall()
    fk_issues = conn.execute("PRAGMA foreign_key_check;").fetchall()

    counts = {}
    for tbl in (
        "datasets", "test_runs", "machines", "raw_snapshots",
        "sensor_measurements", "extracted_features", "predictions",
    ):
        counts[tbl] = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]

    missing_sum, parse_err_sum = conn.execute(
        "SELECT SUM(missing_value_count), SUM(parse_error_count) FROM raw_snapshots"
    ).fetchone()
    null_meas_stats = conn.execute(
        "SELECT COUNT(*) FROM sensor_measurements WHERE rms_value IS NULL OR mean_value IS NULL OR std_value IS NULL"
    ).fetchone()[0]
    temp_nn, curr_nn = conn.execute(
        "SELECT COUNT(temperature_c), COUNT(motor_current_a) FROM sensor_measurements"
    ).fetchone()
    dup_meas = conn.execute(
        "SELECT COUNT(*) FROM (SELECT snapshot_id, channel_number, COUNT(*) c FROM sensor_measurements GROUP BY 1,2 HAVING c > 1)"
    ).fetchone()[0]
    zero_var = conn.execute(
        "SELECT COUNT(*) FROM sensor_measurements WHERE std_value = 0 OR rms_value = 0"
    ).fetchone()[0]
    conn.close()

    report = {
        "validated_at_utc": datetime.now(timezone.utc).isoformat(),
        "ims_zip_sha256": actual_sha,
        "ims_zip_sha256_matches_manifest": True,
        "sqlite_integrity_check": integrity,
        "foreign_key_violations": len(fk_issues),
        "table_counts": counts,
        "total_missing_accelerometer_values": int(missing_sum or 0),
        "total_parse_errors": int(parse_err_sum or 0),
        "null_summary_rows": int(null_meas_stats),
        "non_null_temperature_c": int(temp_nn),
        "non_null_motor_current_a": int(curr_nn),
        "duplicate_channel_rows": int(dup_meas),
        "zero_variance_or_zero_rms_rows": int(zero_var),
    }

    assert integrity == [("ok",)]
    assert len(fk_issues) == 0
    assert counts["raw_snapshots"] == 9464
    assert counts["sensor_measurements"] == 46480
    assert dup_meas == 0

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    RAW_VAL_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"[PHASE 2 OK] Validated 9,464 snapshots, 46,480 channel rows, SHA-256 matched.")
    return report


def extract_all_features() -> pd.DataFrame:
    """Extract waveform time-domain + FFT features for all 46,480 channel records."""
    conn = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    meta_df = pd.read_sql_query(
        """
        SELECT sm.id AS sensor_measurement_id,
               sm.snapshot_id,
               sm.machine_id,
               m.machine_code,
               m.failure_documented,
               m.damage_type,
               tr.id AS test_run_id,
               tr.run_code,
               tr.archive_filename,
               tr.sampling_rate_hz,
               rs.source_member_path,
               rs.source_filename,
               rs.file_sha256,
               rs.sequence_index,
               rs.measured_at,
               rs.seconds_since_prev_snapshot,
               sm.channel_number,
               sm.axis_label,
               sm.rms_value AS db_rms_value,
               sm.mean_value AS db_mean_value,
               sm.std_value AS db_std_value
        FROM sensor_measurements sm
        JOIN raw_snapshots rs ON rs.id = sm.snapshot_id
        JOIN test_runs tr ON tr.id = rs.test_run_id
        JOIN machines m ON m.id = sm.machine_id
        ORDER BY tr.run_code, rs.sequence_index, sm.channel_number
        """,
        conn,
    )
    conn.close()

    assert len(meta_df) == 46480, f"Expected 46,480 rows from DB, got {len(meta_df)}"

    records: list[dict[str, Any]] = []
    max_rms_diff = 0.0
    max_mean_diff = 0.0
    sha_mismatches = 0
    waveforms_analyzed = 0
    t0 = time.time()

    archives_dir = ROOT / "datasets" / "raw" / "nasa_ims" / "archives"
    for run_code, run_df in meta_df.groupby("run_code", sort=True):
        archive_name = run_df["archive_filename"].iloc[0]
        rar_path = archives_dir / archive_name
        fs_hz = float(run_df["sampling_rate_hz"].iloc[0] or DEFAULT_FS_HZ)
        print(f"[PHASE 4-5] Extracting {run_code} from {archive_name} (fs={fs_hz:.0f} Hz)...", flush=True)

        with tempfile.TemporaryDirectory(prefix=f"s4_{run_code}_") as td:
            td_path = Path(td)
            proc = subprocess.run(
                ["tar", "-xf", str(rar_path), "-C", str(td_path)],
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"Failed extracting {archive_name}: {proc.stderr.strip()}")

            snap_groups = run_df.groupby("snapshot_id", sort=False)
            total_snaps = len(snap_groups)
            for idx, (_snap_id, sgroup) in enumerate(snap_groups, 1):
                member_path = sgroup["source_member_path"].iloc[0]
                expected_sha = sgroup["file_sha256"].iloc[0]
                fp = td_path / member_path
                raw_bytes = fp.read_bytes()
                if hashlib.sha256(raw_bytes).hexdigest() != expected_sha:
                    sha_mismatches += 1
                    raise RuntimeError(f"Raw SHA-256 mismatch on {member_path}")

                # Fast NumPy load of unmodified tab-separated ASCII matrix (20480 x C)
                mat = np.fromstring(raw_bytes.decode("ascii"), sep="\t", dtype=np.float64)
                n_ch = int(sgroup["channel_number"].max())
                mat = mat.reshape((-1, n_ch))

                for row in sgroup.itertuples(index=False):
                    sig = mat[:, row.channel_number - 1]
                    feats = extract_waveform_features(sig, fs_hz=fs_hz)
                    waveforms_analyzed += 1

                    # Independent cross-check vs Stage 3 Welford DB moments
                    if feats["rms"] is not None:
                        max_rms_diff = max(max_rms_diff, abs(feats["rms"] - float(row.db_rms_value)))
                    if feats["mean"] is not None:
                        max_mean_diff = max(max_mean_diff, abs(feats["mean"] - float(row.db_mean_value)))

                    rec = {
                        "sensor_measurement_id": int(row.sensor_measurement_id),
                        "snapshot_id": int(row.snapshot_id),
                        "machine_id": int(row.machine_id),
                        "machine_code": row.machine_code,
                        "failure_documented": bool(row.failure_documented),
                        "damage_type": row.damage_type,
                        "test_run_id": int(row.test_run_id),
                        "run_code": row.run_code,
                        "sequence_index": int(row.sequence_index),
                        "source_filename": row.source_filename,
                        "source_member_path": row.source_member_path,
                        "measured_at": row.measured_at,
                        "seconds_since_prev_snapshot": row.seconds_since_prev_snapshot,
                        "channel_number": int(row.channel_number),
                        "axis_label": row.axis_label,
                        "sampling_rate_hz": fs_hz,
                        "preprocessing_version": PREPROCESSING_VERSION,
                    }
                    rec.update(feats)
                    records.append(rec)

                if idx % 1000 == 0 or idx == total_snaps:
                    print(f"  [{run_code}] {idx}/{total_snaps} snapshots ({waveforms_analyzed:,} waveforms, {time.time() - t0:.1f}s)", flush=True)

    assert sha_mismatches == 0
    assert waveforms_analyzed == 46480
    assert max_rms_diff < 1e-6, f"RMS cross-check failed: max_diff={max_rms_diff}"
    assert max_mean_diff < 1e-6, f"Mean cross-check failed: max_diff={max_mean_diff}"

    print(f"[PHASE 4-5 OK] {waveforms_analyzed:,} waveforms analyzed. max_rms_diff={max_rms_diff:.2e}, max_mean_diff={max_mean_diff:.2e}")

    df = pd.DataFrame.from_records(records)
    df = add_causal_temporal_features(df)

    # Phase 3 cleaning audit report
    cleaning_audit = {
        "preprocessing_version": PREPROCESSING_VERSION,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_waveforms_analyzed": int(waveforms_analyzed),
        "total_feature_rows": int(len(df)),
        "sha256_mismatches_during_read": int(sha_mismatches),
        "max_rms_diff_vs_stage3_db": float(max_rms_diff),
        "max_mean_diff_vs_stage3_db": float(max_mean_diff),
        "dropped_nonfinite_samples_total": int(df["dropped_nonfinite"].sum()),
        "constant_signal_rows": int(df["is_constant_signal"].sum()),
        "likely_shutdown_rows_flagged": int(df["is_likely_shutdown"].sum()),
        "likely_shutdown_snapshots": int(df.loc[df["is_likely_shutdown"], "snapshot_id"].nunique()),
        "gap_restart_rows_flagged": int(df["is_gap_restart"].sum()),
        "candidate_anomaly_rows_flagged": int(df["is_candidate_anomaly"].sum()),
        "duplicate_feature_keys": int(df.duplicated(subset=["sensor_measurement_id", "preprocessing_version"]).sum()),
        "quality_flag_counts": {str(k): int(v) for k, v in df["quality_flag"].value_counts().items()},
        "elapsed_seconds": round(time.time() - t0, 2),
        "notes": [
            "No raw measurement rows were modified or deleted.",
            "No missing values were imputed or fabricated.",
            "No bandpass/smoothing filters were applied to raw waveforms; mean was removed strictly inside the FFT call for AC-coupled spectral features.",
            "All rolling and baseline features are strictly causal (past-only, zero future leakage).",
        ],
    }
    CLEANING_JSON.write_text(json.dumps(cleaning_audit, indent=2), encoding="utf-8")
    return df


def _clean_json_val(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        f = float(v)
        return f if math.isfinite(f) else None
    return v


def save_processed_outputs(df: pd.DataFrame) -> dict[str, int]:
    """Save CSV export and idempotently populate extracted_features table."""
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(FEATURES_CSV, index=False)
    print(f"[PHASE 8] Exported CSV: {FEATURES_CSV} ({FEATURES_CSV.stat().st_size:,} bytes, {len(df):,} rows)")

    engine = create_db_engine(Config.SQLALCHEMY_DATABASE_URI)
    session_factory = create_session_factory(engine)

    inserted = 0
    skipped = 0
    extra_cols = [
        "sample_count_valid", "dropped_nonfinite", "mean", "std", "variance", "rms",
        "min", "max", "peak_abs", "freq_resolution_hz", "nyquist_hz",
        "band_energy_0_500_hz", "band_energy_500_2000_hz",
        "band_energy_2000_5000_hz", "band_energy_5000_10000_hz",
        "is_constant_signal", "is_likely_shutdown", "is_gap_restart",
        "wall_clock_hours_elapsed", "active_runtime_hours",
        "rms_roll_mean_6", "rms_roll_std_6", "rms_roll_max_6", "rms_roll_mean_36",
        "rms_delta_1", "rms_rate_per_hour",
        "baseline_mean_rms", "baseline_std_rms", "rms_ratio_to_baseline",
        "baseline_zscore", "is_candidate_anomaly", "quality_flag",
    ]

    with session_scope(session_factory) as session:
        existing_ids = set(
            session.scalars(
                select(ExtractedFeature.sensor_measurement_id).where(
                    ExtractedFeature.preprocessing_version == PREPROCESSING_VERSION
                )
            ).all()
        )

    batch: list[ExtractedFeature] = []
    batch_size = 2000
    for row in df.to_dict(orient="records"):
        sm_id = int(row["sensor_measurement_id"])
        if sm_id in existing_ids:
            skipped += 1
            continue
        extra = {c: _clean_json_val(row.get(c)) for c in extra_cols}
        batch.append(
            ExtractedFeature(
                sensor_measurement_id=sm_id,
                preprocessing_version=PREPROCESSING_VERSION,
                kurtosis=_clean_json_val(row.get("kurtosis")),
                skewness=_clean_json_val(row.get("skewness")),
                crest_factor=_clean_json_val(row.get("crest_factor")),
                shape_factor=_clean_json_val(row.get("shape_factor")),
                impulse_factor=_clean_json_val(row.get("impulse_factor")),
                peak_to_peak=_clean_json_val(row.get("peak_to_peak")),
                energy=_clean_json_val(row.get("energy")),
                dominant_freq_hz=_clean_json_val(row.get("dominant_freq_hz")),
                spectral_energy=_clean_json_val(row.get("spectral_energy")),
                spectral_centroid_hz=_clean_json_val(row.get("spectral_centroid_hz")),
                extra_features_json=json.dumps(extra),
            )
        )
        if len(batch) >= batch_size:
            with session_scope(session_factory) as session:
                session.add_all(batch)
            inserted += len(batch)
            batch.clear()

    if batch:
        with session_scope(session_factory) as session:
            session.add_all(batch)
        inserted += len(batch)
        batch.clear()

    engine.dispose()
    print(f"[PHASE 8 OK] extracted_features: inserted={inserted:,}, skipped_existing={skipped:,}")
    return {"inserted": inserted, "skipped": skipped}


def main() -> int:
    run_phase2_validation()
    df = extract_all_features()
    db_res = save_processed_outputs(df)

    # Post-check IMS.zip SHA-256 unchanged
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert compute_sha256(IMS_ZIP) == manifest["datasets"]["nasa_ims"]["checksums"]["sha256"]
    print(json.dumps({"status": "completed", "rows": len(df), "db": db_res}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

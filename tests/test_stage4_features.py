"""Stage 4 comprehensive preprocessing, feature extraction, causality & integrity tests.

All synthetic mathematical fixtures (sine wave, constant signal, leakage perturbation)
are strictly isolated in memory and NEVER touch the production database or datasets/.
"""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sqlalchemy.exc import IntegrityError

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db import create_db_engine, create_session_factory, session_scope
from app.ml.feature_extraction import (
    DEFAULT_FS_HZ,
    PREPROCESSING_VERSION,
    add_causal_temporal_features,
    extract_waveform_features,
)
from app.models import ExtractedFeature

DB_PATH = ROOT / "database" / "workshop_forecaster.db"
IMS_ZIP = ROOT / "datasets" / "raw" / "nasa_ims" / "IMS.zip"
MANIFEST_PATH = ROOT / "datasets" / "raw" / "dataset_manifest.json"
FEATURES_CSV = ROOT / "datasets" / "processed" / "nasa_ims_features_v1.csv"
EDA_DIR = ROOT / "reports" / "stage4_eda"
EDA_SUMMARY = ROOT / "datasets" / "processed" / "nasa_ims_eda_summary_v1.json"


@pytest.fixture(scope="module")
def db_conn():
    conn = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    conn.execute("PRAGMA foreign_keys=ON;")
    yield conn
    conn.close()


@pytest.fixture(scope="module")
def features_df():
    assert FEATURES_CSV.is_file(), f"Processed CSV missing: {FEATURES_CSV}"
    return pd.read_csv(FEATURES_CSV)


def test_original_raw_archive_sha256_unchanged() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    expected = manifest["datasets"]["nasa_ims"]["checksums"]["sha256"]
    h = hashlib.sha256()
    with IMS_ZIP.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
    assert h.hexdigest() == expected


def test_original_snapshot_and_channel_counts_unchanged(db_conn: sqlite3.Connection) -> None:
    assert db_conn.execute("SELECT COUNT(*) FROM raw_snapshots").fetchone()[0] == 9464
    assert db_conn.execute("SELECT COUNT(*) FROM sensor_measurements").fetchone()[0] == 46480
    assert db_conn.execute("SELECT COUNT(*) FROM extracted_features").fetchone()[0] == 46480


def test_foreign_key_and_sqlite_integrity(db_conn: sqlite3.Connection) -> None:
    assert db_conn.execute("PRAGMA integrity_check;").fetchall() == [("ok",)]
    assert db_conn.execute("PRAGMA foreign_key_check;").fetchall() == []


def test_feature_calculation_correctness_analytic_sine() -> None:
    """Isolated analytic check: pure 1000 Hz sine wave, amp=2.0 g, DC offset=+0.5 g."""
    fs = 20000.0
    n = 20480
    t = np.arange(n, dtype=np.float64) / fs
    sig = 0.5 + 2.0 * np.sin(2.0 * np.pi * 1000.0 * t)
    f = extract_waveform_features(sig, fs_hz=fs)

    assert f["mean"] == pytest.approx(0.5, abs=1e-2)
    assert f["std"] == pytest.approx(2.0 / math.sqrt(2.0), abs=1e-2)
    assert f["variance"] == pytest.approx(2.0, abs=3e-2)
    assert f["peak_to_peak"] == pytest.approx(4.0, abs=1e-2)
    # Closest FFT bin to 1000 Hz at df=20000/20480=0.9765625 Hz is bin 1024 = EXACT 1000.0 Hz!
    assert f["dominant_freq_hz"] == pytest.approx(1000.0, abs=1e-9)
    assert f["freq_resolution_hz"] == pytest.approx(20000.0 / 20480.0, abs=1e-9)
    assert f["nyquist_hz"] == pytest.approx(10000.0, abs=1e-9)
    assert f["spectral_energy"] == pytest.approx(2.0, abs=5e-2)
    assert f["kurtosis"] is not None and 1.4 < f["kurtosis"] < 1.6  # pure sine Pearson kurtosis = 1.5


def test_independent_real_nasa_ims_waveform_validation(db_conn: sqlite3.Connection) -> None:
    """Re-read 1 real snapshot directly from 2nd_test.rar and verify DB extracted_features matches."""
    row = db_conn.execute(
        """
        SELECT sm.id, rs.source_archive_path, rs.source_member_path,
               ef.kurtosis, ef.skewness, ef.crest_factor, ef.dominant_freq_hz,
               ef.spectral_energy, ef.peak_to_peak, ef.energy
        FROM extracted_features ef
        JOIN sensor_measurements sm ON sm.id = ef.sensor_measurement_id
        JOIN raw_snapshots rs ON rs.id = sm.snapshot_id
        JOIN test_runs tr ON tr.id = rs.test_run_id
        WHERE tr.run_code = 'IMS_SET_2' AND rs.sequence_index = 500 AND sm.channel_number = 1
        """
    ).fetchone()
    assert row is not None
    _sm_id, arch_rel, member, db_kurt, db_skew, db_cf, db_dom, db_se, db_ptp, db_en = row
    raw = subprocess.run(["tar", "-xOf", str(ROOT / arch_rel), member], capture_output=True, check=True).stdout
    mat = np.fromstring(raw.decode("ascii"), sep="\t", dtype=np.float64).reshape((-1, 4))
    indep = extract_waveform_features(mat[:, 0], fs_hz=DEFAULT_FS_HZ)

    assert db_kurt == pytest.approx(indep["kurtosis"], rel=1e-9)
    assert db_skew == pytest.approx(indep["skewness"], rel=1e-9)
    assert db_cf == pytest.approx(indep["crest_factor"], rel=1e-9)
    assert db_dom == pytest.approx(indep["dominant_freq_hz"], rel=1e-9)
    assert db_se == pytest.approx(indep["spectral_energy"], rel=1e-9)
    assert db_ptp == pytest.approx(indep["peak_to_peak"], rel=1e-9)
    assert db_en == pytest.approx(indep["energy"], rel=1e-9)


def test_sampling_frequency_and_fft_bin_bounds(features_df: pd.DataFrame) -> None:
    assert (features_df["sampling_rate_hz"] == 20000.0).all()
    assert np.allclose(features_df["freq_resolution_hz"], 20000.0 / 20480.0)
    assert (features_df["nyquist_hz"] == 10000.0).all()
    dom = features_df["dominant_freq_hz"].dropna()
    assert (dom > 0.0).all() and (dom <= 10000.0).all()
    cent = features_df["spectral_centroid_hz"].dropna()
    assert (cent > 0.0).all() and (cent <= 10000.0).all()


def test_numerical_stability_edge_cases() -> None:
    zeros = np.zeros(1024, dtype=np.float64)
    fz = extract_waveform_features(zeros, fs_hz=20000.0)
    assert fz["is_constant_signal"] is True
    assert fz["crest_factor"] is None
    assert fz["impulse_factor"] is None
    assert fz["shape_factor"] is None
    assert fz["kurtosis"] is None
    assert fz["skewness"] is None
    assert fz["dominant_freq_hz"] is None

    const = np.full(1024, 3.5, dtype=np.float64)
    fc = extract_waveform_features(const, fs_hz=20000.0)
    assert fc["is_constant_signal"] is True
    assert fc["mean"] == pytest.approx(3.5)
    assert fc["std"] == pytest.approx(0.0)
    assert fc["kurtosis"] is None

    with_nan = np.array([1.0, np.nan, 2.0, np.inf, -1.0, 0.5], dtype=np.float64)
    fn = extract_waveform_features(with_nan, fs_hz=20000.0)
    assert fn["sample_count_valid"] == 4
    assert fn["dropped_nonfinite"] == 2
    assert fn["rms"] is not None and math.isfinite(fn["rms"])


def test_null_missing_and_finite_audit(features_df: pd.DataFrame) -> None:
    assert int(features_df["dropped_nonfinite"].sum()) == 0
    assert int(features_df["is_constant_signal"].sum()) == 0
    required_cols = [
        "mean", "std", "variance", "rms", "min", "max", "peak_to_peak",
        "skewness", "kurtosis", "crest_factor", "impulse_factor", "shape_factor",
        "dominant_freq_hz", "spectral_energy", "spectral_centroid_hz",
    ]
    for col in required_cols:
        assert features_df[col].isna().sum() == 0, f"Unexpected NULLs in {col}"
        assert np.isfinite(features_df[col].values).all(), f"Non-finite values in {col}"


def test_shutdown_rows_flagged_not_deleted(features_df: pd.DataFrame) -> None:
    s2_shut = features_df[(features_df["run_code"] == "IMS_SET_2") & (features_df["sequence_index"].isin([982, 983]))]
    assert len(s2_shut) == 8
    assert s2_shut["is_likely_shutdown"].all()

    s3_shut = features_df[(features_df["run_code"] == "IMS_SET_3") & (features_df["sequence_index"] == 6323)]
    assert len(s3_shut) == 4
    assert s3_shut["is_likely_shutdown"].all()

    assert int(features_df["is_likely_shutdown"].sum()) == 12


def test_duplicate_feature_prevention_csv_and_db(features_df: pd.DataFrame, db_conn: sqlite3.Connection) -> None:
    assert features_df.duplicated(subset=["sensor_measurement_id", "preprocessing_version"]).sum() == 0

    dup_db = db_conn.execute(
        "SELECT COUNT(*) FROM (SELECT sensor_measurement_id, preprocessing_version, COUNT(*) c FROM extracted_features GROUP BY 1,2 HAVING c > 1)"
    ).fetchone()[0]
    assert dup_db == 0

    # Verify DB UNIQUE constraint directly via rolled-back transaction attempt on an existing row
    existing_sm = db_conn.execute(
        "SELECT sensor_measurement_id FROM extracted_features LIMIT 1"
    ).fetchone()[0]
    engine = create_db_engine(f"sqlite:///{DB_PATH.as_posix()}")
    factory = create_session_factory(engine)
    with pytest.raises(IntegrityError):
        with session_scope(factory) as s:
            s.add(
                ExtractedFeature(
                    sensor_measurement_id=existing_sm,
                    preprocessing_version=PREPROCESSING_VERSION,
                )
            )
    engine.dispose()


def test_timestamp_traceability_and_provenance(features_df: pd.DataFrame, db_conn: sqlite3.Connection) -> None:
    assert (features_df["preprocessing_version"] == PREPROCESSING_VERSION).all()
    assert set(features_df["run_code"].unique()) == {"IMS_SET_1", "IMS_SET_2", "IMS_SET_3"}

    # Every extracted_features row links to a genuine nasa_ims sensor_measurement
    bad_origin = db_conn.execute(
        """
        SELECT COUNT(*) FROM extracted_features ef
        JOIN sensor_measurements sm ON sm.id = ef.sensor_measurement_id
        JOIN machines m ON m.id = sm.machine_id
        JOIN datasets d ON d.id = m.dataset_id
        WHERE d.dataset_key != 'nasa_ims' OR d.is_synthetic != 0
        """
    ).fetchone()[0]
    assert bad_origin == 0

    # Spot check exact timestamp equality
    sample = features_df.iloc[1234]
    db_ts, db_mid, db_rid = db_conn.execute(
        """
        SELECT rs.measured_at, sm.machine_id, rs.test_run_id
        FROM sensor_measurements sm
        JOIN raw_snapshots rs ON rs.id = sm.snapshot_id
        WHERE sm.id = ?
        """,
        (int(sample["sensor_measurement_id"]),),
    ).fetchone()
    assert str(sample["measured_at"]) == str(db_ts)
    assert int(sample["machine_id"]) == int(db_mid)
    assert int(sample["test_run_id"]) == int(db_rid)


def test_strict_causality_no_future_data_leakage() -> None:
    """Perturbing a future row must NEVER change any earlier row's derived features."""
    n = 80
    base_rows = []
    for i in range(n):
        base_rows.append({
            "sensor_measurement_id": i + 1,
            "snapshot_id": i + 1,
            "machine_id": 1,
            "test_run_id": 1,
            "channel_number": 1,
            "sequence_index": i,
            "measured_at": pd.Timestamp("2004-02-12 10:00:00") + pd.Timedelta(minutes=10 * i),
            "seconds_since_prev_snapshot": None if i == 0 else 600.0,
            "rms": 0.10 + 0.0005 * i,
            "is_constant_signal": False,
        })
    df_orig = pd.DataFrame(base_rows)
    df_pert = df_orig.copy()
    # Huge future spike at row index 60 (must NOT affect rows 0..59!)
    df_pert.loc[60:, "rms"] = 99.9

    out_orig = add_causal_temporal_features(df_orig)
    out_pert = add_causal_temporal_features(df_pert)

    causal_cols = [
        "rms_roll_mean_6", "rms_roll_std_6", "rms_roll_max_6", "rms_roll_mean_36",
        "rms_delta_1", "rms_rate_per_hour", "baseline_mean_rms", "baseline_std_rms",
        "rms_ratio_to_baseline", "baseline_zscore", "is_candidate_anomaly",
    ]
    for col in causal_cols:
        pd.testing.assert_series_equal(
            out_orig.loc[:59, col],
            out_pert.loc[:59, col],
            check_exact=False,
            rtol=1e-12,
            atol=1e-12,
        )


def test_eda_charts_and_summary_generated() -> None:
    assert EDA_SUMMARY.is_file()
    summary = json.loads(EDA_SUMMARY.read_text(encoding="utf-8"))
    assert len(summary["charts_generated"]) == 10
    for rel in summary["charts_generated"]:
        p = ROOT / rel
        assert p.is_file() and p.stat().st_size > 10_000, f"Missing/tiny EDA chart: {rel}"

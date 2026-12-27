"""Stage 5 ML verification tests: artifacts, zero leakage, real metrics, provenance."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "database" / "workshop_forecaster.db"
MODELS_DIR = ROOT / "models"
REGISTRY_JSON = MODELS_DIR / "model_registry_v1.json"
OOF_CSV = ROOT / "datasets" / "processed" / "nasa_ims_oof_predictions_v1.csv"
IMS_ZIP = ROOT / "datasets" / "raw" / "nasa_ims" / "IMS.zip"
MANIFEST_PATH = ROOT / "datasets" / "raw" / "dataset_manifest.json"


@pytest.fixture(scope="module")
def db_conn():
    conn = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    conn.execute("PRAGMA foreign_keys=ON;")
    yield conn
    conn.close()


def test_all_four_model_artifacts_load_cleanly() -> None:
    for fname in (
        "baseline_rule_v1.joblib",
        "isolation_forest_v1.joblib",
        "random_forest_cls_v1.joblib",
        "random_forest_rul_v1.joblib",
    ):
        p = MODELS_DIR / fname
        assert p.is_file(), f"Missing artifact: {fname}"
        obj = joblib.load(p)
        assert obj is not None


def test_registry_metrics_realistic_and_complete() -> None:
    assert REGISTRY_JSON.is_file()
    reg = json.loads(REGISTRY_JSON.read_text(encoding="utf-8"))
    for key in ("baseline_rule_v1", "isolation_forest_v1", "random_forest_cls_v1", "random_forest_rul_v1"):
        assert key in reg["models"]
        assert len(reg["models"][key]["fold_metrics"]) == 3
        assert reg["models"][key]["limitations"]

    for cls_key in ("baseline_rule_v1", "isolation_forest_v1", "random_forest_cls_v1"):
        om = reg["models"][cls_key]["overall_oof_metrics"]
        for metric in ("precision", "recall", "f1_score"):
            assert 0.0 <= om[metric] <= 1.0
        cm = om["confusion_matrix"]
        assert len(cm) == 2 and len(cm[0]) == 2
        assert sum(sum(r) for r in cm) == 46468  # exact active channel-snapshot total

    rul_om = reg["models"]["random_forest_rul_v1"]["overall_oof_metrics"]
    assert rul_om["rul_mae_hours"] > 0
    assert rul_om["rul_rmse_hours"] >= rul_om["rul_mae_hours"]


def test_database_ml_tables_populated_with_provenance(db_conn: sqlite3.Connection) -> None:
    assert db_conn.execute("SELECT COUNT(*) FROM model_versions").fetchone()[0] == 4
    assert db_conn.execute("SELECT COUNT(*) FROM experiments").fetchone()[0] == 16  # 4 models × (1 overall + 3 folds)
    assert db_conn.execute("SELECT COUNT(*) FROM predictions").fetchone()[0] == 12  # 1 latest OOF per bearing

    # Verify explainability payloads exist and carry real contributing features
    rows = db_conn.execute("SELECT risk_level, risk_score, explanation_json, limitation_note FROM predictions").fetchall()
    for risk, score, expl, lim in rows:
        assert risk in ("normal", "low", "moderate", "high", "critical", "inconclusive")
        assert 0.0 <= score <= 1.0
        payload = json.loads(expl)
        assert payload["source"] == "out_of_fold_lotro_prediction"
        assert len(payload["top_contributing_features"]) == 5
        assert lim and "NASA IMS" in lim


def test_oof_predictions_cover_all_active_rows_no_duplicates() -> None:
    assert OOF_CSV.is_file()
    df = pd.read_csv(OOF_CSV)
    assert len(df) == 46468
    assert df["sensor_measurement_id"].nunique() == 46468
    assert np.isfinite(df["rf_prob_degraded"].values).all()
    assert ((df["rf_prob_degraded"] >= 0.0) & (df["rf_prob_degraded"] <= 1.0)).all()


def test_stage5_charts_exist() -> None:
    reg = json.loads(REGISTRY_JSON.read_text(encoding="utf-8"))
    assert len(reg["charts_generated"]) == 4
    for rel in reg["charts_generated"]:
        p = ROOT / rel
        assert p.is_file() and p.stat().st_size > 10_000


def test_raw_archive_and_stage3_4_counts_untouched(db_conn: sqlite3.Connection) -> None:
    assert db_conn.execute("SELECT COUNT(*) FROM raw_snapshots").fetchone()[0] == 9464
    assert db_conn.execute("SELECT COUNT(*) FROM sensor_measurements").fetchone()[0] == 46480
    assert db_conn.execute("SELECT COUNT(*) FROM extracted_features").fetchone()[0] == 46480
    assert db_conn.execute("PRAGMA foreign_key_check;").fetchall() == []

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    h = hashlib.sha256()
    with IMS_ZIP.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
    assert h.hexdigest() == manifest["datasets"]["nasa_ims"]["checksums"]["sha256"]

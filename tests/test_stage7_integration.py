"""Stage 7 comprehensive backend, ML, security, export & frontend integration tests."""

from __future__ import annotations

import hashlib
import io
import json
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app

DB_PATH = ROOT / "database" / "workshop_forecaster.db"
IMS_ZIP = ROOT / "datasets" / "raw" / "nasa_ims" / "IMS.zip"


@pytest.fixture(scope="module")
def client():
    app = create_app("production")
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client


def test_health_system_info_and_security_headers(client) -> None:
    for path in ("/api/health", "/api/v1/health"):
        r = client.get(path)
        assert r.status_code == 200
        body = r.get_json()
        assert body["status"] == "ok"
        assert body["database"] == "connected"
        assert body["data_policy"] == "REAL_WORLD_PUBLIC_DATA_ONLY"
        assert r.headers.get("X-Content-Type-Options") == "nosniff"
        assert r.headers.get("X-Frame-Options") == "SAMEORIGIN"
        assert "default-src 'self'" in (r.headers.get("Content-Security-Policy") or "")

    info = client.get("/api/v1/system/info")
    assert info.status_code == 200
    assert len(info.get_json()["supported_models"]) == 4


def test_static_frontend_pages_served(client) -> None:
    for path in (
        "/",
        "/pages/dashboard.html",
        "/pages/datasets.html",
        "/pages/predict.html",
        "/pages/analytics.html",
        "/pages/inspections.html",
        "/pages/reports.html",
        "/assets/css/tokens.css",
        "/assets/js/api.js",
    ):
        r = client.get(path)
        assert r.status_code == 200, f"Failed serving {path}: {r.status_code}"


def test_dashboard_overview_and_trends_match_sqlite(client) -> None:
    r = client.get("/api/analytics/overview")
    assert r.status_code == 200
    d = r.get_json()
    assert d["datasets"] == 3
    assert d["test_runs"] == 3
    assert d["machines"] == 12
    assert d["documented_failed_bearings"] == 4
    assert d["raw_snapshots"] == 9464
    assert d["sensor_measurements"] == 46480
    assert d["extracted_features"] == 46480
    assert d["model_versions"] == 4
    assert d["experiments"] == 16
    assert d["predictions"] == 12

    tr = client.get("/api/analytics/trends?run_code=IMS_SET_3&metric=rms")
    assert tr.status_code == 200
    tbody = tr.get_json()
    assert tbody["data_category"] == "MEASURED"
    assert len(tbody["series"]) == 4
    assert all(len(s["points"]) > 10 for s in tbody["series"])

    # Invalid trend params rejected cleanly
    assert client.get("/api/analytics/trends?run_code=FAKE_SET").status_code == 400
    assert client.get("/api/analytics/trends?metric=fake_metric").status_code == 400


def test_datasets_measurements_and_bearings_endpoints(client) -> None:
    ds = client.get("/api/datasets")
    assert ds.status_code == 200
    items = ds.get_json()
    assert len(items) == 3
    nasa = next(x for x in items if x["dataset_key"] == "nasa_ims")
    assert nasa["status"] == "active"
    assert nasa["archive_sha256"] == "6cb42c263b0281c725abf99f4b9fcf49915c949f31dbd2333877dc2e06ce9ec2"
    assert client.get("/api/datasets/99999").status_code == 404

    meas = client.get("/api/measurements?run_code=IMS_SET_3&search=B3&page=1&page_size=10")
    assert meas.status_code == 200
    mb = meas.get_json()
    assert mb["total"] == 6324
    assert len(mb["items"]) == 10
    assert mb["items"][0]["temperature_c"] is None
    assert mb["items"][0]["motor_current_a"] is None

    assert client.get("/api/measurements?page_size=999").status_code == 400
    assert client.get("/api/v1/bearings/INVALID_ID").status_code == 404

    hist = client.get("/api/v1/bearings/IMS-S3-B3/history?page=1&page_size=5")
    assert hist.status_code == 200
    assert hist.get_json()["total"] == 6324

    feats = client.get("/api/v1/bearings/IMS-S3-B3/features?page=1&page_size=5")
    assert feats.status_code == 200
    assert feats.get_json()["data_category"] == "CALCULATED"


def test_models_experiments_predictions_and_provenance(client) -> None:
    assert len(client.get("/api/v1/models").get_json()) == 4
    assert client.get("/api/v1/models/random_forest_cls_v1").status_code == 200
    assert client.get("/api/v1/models/nonexistent").status_code == 404

    exps = client.get("/api/v1/experiments").get_json()
    assert len(exps) == 16
    assert client.get("/api/v1/experiments/99999").status_code == 404

    preds = client.get("/api/predictions").get_json()
    assert len(preds) == 12
    assert client.get("/api/v1/bearings/IMS-S3-B3/predictions").status_code == 200
    assert client.get("/api/v1/bearings/UNKNOWN/predictions").status_code == 404

    prov = client.get("/api/v1/provenance/summary").get_json()
    assert prov["predictions_without_snapshot_link"] == 0
    pp = client.get(f"/api/v1/provenance/predictions/{preds[0]['id']}")
    assert pp.status_code == 200
    assert len(pp.get_json()["source_file_sha256"]) == 64


def test_all_four_models_live_prediction_and_reproducibility(client) -> None:
    for mtag in ("baseline_rule_v1", "isolation_forest_v1", "random_forest_cls_v1", "random_forest_rul_v1"):
        r1 = client.post("/api/predictions/run", json={"machine_id": "IMS-S3-B3", "model_version": mtag})
        r2 = client.post("/api/predictions/run", json={"machine_id": "IMS-S3-B3", "model_version": mtag})
        assert r1.status_code == 200, f"Failed {mtag}: {r1.get_json()}"
        b1, b2 = r1.get_json(), r2.get_json()
        assert b1["model_version"] == mtag
        assert b1["risk_level"] == b2["risk_level"]
        assert b1["risk_score"] == b2["risk_score"]
        assert b1["anomaly_score"] == b2["anomaly_score"]
        assert b1["predicted_rul_hours"] == b2["predicted_rul_hours"]
        assert len(b1["explanation"]["top_contributing_features"]) == 5
        assert b1["source_file_sha256"]

    # Invalid inputs rejected cleanly
    assert client.post("/api/predictions/run", json={"machine_id": "IMS-S3-B3", "model_version": "fake_model"}).status_code == 400
    assert client.post("/api/predictions/run", json={"machine_id": "DOES_NOT_EXIST"}).status_code == 404
    assert client.post("/api/predictions/run", json={}).status_code == 400


def test_direct_forecast_endpoints_and_validation(client) -> None:
    # Pull authentic feature dict from DB API (no synthetic payload!)
    f_row = client.get("/api/v1/bearings/IMS-S3-B3/features?page=1&page_size=1").get_json()["items"][0]
    extra = f_row["extra"]
    payload = {
        "features": {
            "rms": extra["rms"],
            "std": extra["std"],
            "peak_to_peak": f_row["peak_to_peak"],
            "peak_abs": extra["peak_abs"],
            "skewness": f_row["skewness"],
            "kurtosis": f_row["kurtosis"],
            "crest_factor": f_row["crest_factor"],
            "impulse_factor": f_row["impulse_factor"],
            "shape_factor": f_row["shape_factor"],
            "dominant_freq_hz": f_row["dominant_freq_hz"],
            "spectral_energy": f_row["spectral_energy"],
            "spectral_centroid_hz": f_row["spectral_centroid_hz"],
            "band_energy_0_500_hz": extra["band_energy_0_500_hz"],
            "band_energy_500_2000_hz": extra["band_energy_500_2000_hz"],
            "band_energy_2000_5000_hz": extra["band_energy_2000_5000_hz"],
            "band_energy_5000_10000_hz": extra["band_energy_5000_10000_hz"],
            "rms_roll_mean_6": extra["rms_roll_mean_6"],
            "rms_roll_std_6": extra["rms_roll_std_6"] if extra["rms_roll_std_6"] is not None else 0.0,
            "rms_roll_max_6": extra["rms_roll_max_6"],
            "rms_roll_mean_36": extra["rms_roll_mean_36"],
            "rms_ratio_to_baseline": extra["rms_ratio_to_baseline"] if extra["rms_ratio_to_baseline"] is not None else 1.0,
        }
    }

    ra = client.post("/api/v1/forecast/anomaly", json=payload)
    assert ra.status_code == 200 and "anomaly_score" in ra.get_json()
    assert "NOT a failure probability" in ra.get_json()["score_note"]

    rc = client.post("/api/v1/forecast/classification", json=payload)
    assert rc.status_code == 200 and 0.0 <= rc.get_json()["failure_risk_score"] <= 1.0

    rr = client.post("/api/v1/forecast/rul", json=payload)
    assert rr.status_code == 200 and rr.get_json()["predicted_rul_hours"] >= 0.0

    # Reject missing feature
    bad = {"features": {"rms": 0.1}}
    assert client.post("/api/v1/forecast/classification", json=bad).status_code == 400


def test_inspection_planner_and_csv_validation(client) -> None:
    r = client.post("/api/inspections/plan", json={"technician_count": 2, "inspection_duration_minutes": 45, "shift_hours": 8})
    assert r.status_code == 200
    body = r.get_json()
    assert body["assumptions"]["is_user_assumption"] is True
    assert len(body["queue"]) == 12
    assert all(q["is_user_assumption"] is True for q in body["queue"])

    assert client.post("/api/inspections/plan", json={"technician_count": 0, "inspection_duration_minutes": 45, "shift_hours": 8}).status_code == 400

    # CSV upload validation (non-destructive)
    good_csv = b"timestamp,rms,kurtosis\n2026-01-01 00:00:00,0.12,3.1\n"
    ru = client.post("/api/datasets/upload", data={"file": (io.BytesIO(good_csv), "check.csv")}, content_type="multipart/form-data")
    assert ru.status_code == 200
    assert ru.get_json()["persisted_to_database"] is False

    # Reject non-CSV
    rb = client.post("/api/datasets/upload", data={"file": (io.BytesIO(b"hello"), "bad.txt")}, content_type="multipart/form-data")
    assert rb.status_code == 400


def test_report_exports_csv_and_pdf(client) -> None:
    for scope in ("overview", "models", "provenance"):
        rc = client.get(f"/api/reports/export?format=csv&scope={scope}")
        assert rc.status_code == 200
        assert b"Workshop Machine Failure Forecaster" in rc.data

        rp = client.get(f"/api/reports/export?format=pdf&scope={scope}")
        assert rp.status_code == 200
        assert rp.data.startswith(b"%PDF-")

    assert client.get("/api/reports/export?format=xlsx").status_code == 400


def test_raw_archive_and_database_completely_unchanged() -> None:
    conn = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    assert conn.execute("PRAGMA integrity_check;").fetchall() == [("ok",)]
    assert conn.execute("PRAGMA foreign_key_check;").fetchall() == []
    assert conn.execute("SELECT COUNT(*) FROM raw_snapshots").fetchone()[0] == 9464
    assert conn.execute("SELECT COUNT(*) FROM sensor_measurements").fetchone()[0] == 46480
    assert conn.execute("SELECT COUNT(*) FROM extracted_features").fetchone()[0] == 46480
    assert conn.execute("SELECT COUNT(*) FROM model_versions").fetchone()[0] == 4
    assert conn.execute("SELECT COUNT(*) FROM experiments").fetchone()[0] == 16
    assert conn.execute("SELECT COUNT(*) FROM predictions").fetchone()[0] == 12
    conn.close()

    h = hashlib.sha256()
    with IMS_ZIP.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
    assert h.hexdigest() == "6cb42c263b0281c725abf99f4b9fcf49915c949f31dbd2333877dc2e06ce9ec2"

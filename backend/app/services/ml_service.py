"""Read-only Stage 5 ML model loading & authentic inference service.

Loads ONLY the 4 approved Stage 5 Joblib artifacts without retraining,
randomness, or fabricated fallbacks. Clearly separates:
- anomaly_detection (isolation_forest_v1 -> anomaly score & flag, NOT probability)
- failure_risk      (random_forest_cls_v1 -> probability & risk level; baseline_rule_v1 -> rule flag)
- rul_estimation    (random_forest_rul_v1 -> indicative hours + extrapolation limit warning)
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import BASE_DIR
from app.models import ExtractedFeature, Machine, RawSnapshot, SensorMeasurement, TestRun

MODELS_DIR = BASE_DIR / "models"
REGISTRY_PATH = MODELS_DIR / "model_registry_v1.json"
REF_STATS_PATH = MODELS_DIR / "healthy_reference_stats_v1.json"

SUPPORTED_MODELS = (
    "baseline_rule_v1",
    "isolation_forest_v1",
    "random_forest_cls_v1",
    "random_forest_rul_v1",
)

STAGE5_LIMITATIONS = (
    "Trained exclusively on NASA IMS laboratory endurance test rig data (constant 2,000 RPM, "
    "6,000 lbs radial load, vibration only; temperature and motor current are NULL). "
    "Shared-shaft mechanical coupling can elevate risk scores on adjacent non-failed sibling bearings. "
    "RUL regression carries high uncertainty (only 4 documented failed bearings across 3 sessions; "
    "IMS_SET_3 MAE 291.97 h due to 341.27 h training ceiling) and is unvalidated on non-failed bearings."
)


@lru_cache(maxsize=1)
def load_registry() -> dict[str, Any]:
    if not REGISTRY_PATH.is_file():
        raise FileNotFoundError(f"Model registry missing: {REGISTRY_PATH}")
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_reference_stats() -> dict[str, Any]:
    if not REF_STATS_PATH.is_file():
        raise FileNotFoundError(f"Reference stats missing: {REF_STATS_PATH}")
    return json.loads(REF_STATS_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=4)
def load_artifact(version_tag: str) -> Any:
    if version_tag not in SUPPORTED_MODELS:
        raise ValueError(f"Unsupported model version '{version_tag}'.")
    path = MODELS_DIR / f"{version_tag}.joblib"
    if not path.is_file():
        raise FileNotFoundError(f"Model artifact missing: {path}")
    return joblib.load(path)


def _risk_level(prob: float, is_anom: bool | None = None) -> str:
    if prob >= 0.75:
        return "critical"
    if prob >= 0.50:
        return "high"
    if prob >= 0.30 or (is_anom is True and prob >= 0.20):
        return "moderate"
    if prob >= 0.12 or is_anom is True:
        return "low"
    return "normal"


def _extract_feature_dict(ef: ExtractedFeature, sm: SensorMeasurement) -> dict[str, float]:
    extra = json.loads(ef.extra_features_json) if ef.extra_features_json else {}
    raw: dict[str, Any] = {
        "rms": extra.get("rms", sm.rms_value),
        "std": extra.get("std", sm.std_value),
        "peak_to_peak": ef.peak_to_peak,
        "peak_abs": extra.get("peak_abs", sm.peak_abs_value),
        "skewness": ef.skewness,
        "kurtosis": ef.kurtosis,
        "crest_factor": ef.crest_factor,
        "impulse_factor": ef.impulse_factor,
        "shape_factor": ef.shape_factor,
        "dominant_freq_hz": ef.dominant_freq_hz,
        "spectral_energy": ef.spectral_energy,
        "spectral_centroid_hz": ef.spectral_centroid_hz,
        "band_energy_0_500_hz": extra.get("band_energy_0_500_hz"),
        "band_energy_500_2000_hz": extra.get("band_energy_500_2000_hz"),
        "band_energy_2000_5000_hz": extra.get("band_energy_2000_5000_hz"),
        "band_energy_5000_10000_hz": extra.get("band_energy_5000_10000_hz"),
        "rms_roll_mean_6": extra.get("rms_roll_mean_6"),
        "rms_roll_std_6": extra.get("rms_roll_std_6") if extra.get("rms_roll_std_6") is not None else 0.0,
        "rms_roll_max_6": extra.get("rms_roll_max_6"),
        "rms_roll_mean_36": extra.get("rms_roll_mean_36"),
        "rms_ratio_to_baseline": extra.get("rms_ratio_to_baseline") if extra.get("rms_ratio_to_baseline") is not None else 1.0,
    }
    return raw


def _validate_feature_vector(values: dict[str, Any], feature_cols: list[str]) -> np.ndarray:
    vec = []
    for col in feature_cols:
        if col not in values or values[col] is None:
            raise ValueError(f"Missing required feature '{col}'.")
        try:
            f = float(values[col])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid numeric value for feature '{col}'.") from exc
        if not math.isfinite(f):
            raise ValueError(f"Non-finite value for feature '{col}'.")
        vec.append(f)
    return np.array([vec], dtype=np.float64)


def _compute_contributions(values: dict[str, float], top_k: int = 5) -> list[dict[str, Any]]:
    ref = load_reference_stats()
    reg = load_registry()
    imps = reg["models"]["random_forest_cls_v1"].get("feature_importances", {})
    medians = ref["medians"]
    iqrs = ref["iqrs"]
    scored = []
    for col in reg["feature_cols"]:
        val = float(values[col])
        med = float(medians[col])
        iqr = max(float(iqrs[col]), 1e-9)
        z = (val - med) / iqr
        imp = float(imps.get(col, 0.0))
        scored.append({
            "feature": col,
            "value": round(val, 5),
            "healthy_median": round(med, 5),
            "robust_z_shift": round(z, 2),
            "model_importance": round(imp, 4),
            "contribution_score": round(abs(z) * imp, 4),
        })
    scored.sort(key=lambda d: d["contribution_score"], reverse=True)
    return scored[:top_k]


def _get_latest_active_feature_row(
    session: Session,
    machine_identifier: int | str,
) -> tuple[Machine, TestRun | None, RawSnapshot, SensorMeasurement, ExtractedFeature]:
    if isinstance(machine_identifier, int) or (isinstance(machine_identifier, str) and machine_identifier.isdigit()):
        m = session.get(Machine, int(machine_identifier))
    else:
        m = session.scalar(select(Machine).where(Machine.machine_code == machine_identifier))
    if m is None:
        raise LookupError(f"Bearing/machine '{machine_identifier}' not found.")

    rows = session.execute(
        select(TestRun, RawSnapshot, SensorMeasurement, ExtractedFeature)
        .join(RawSnapshot, RawSnapshot.test_run_id == TestRun.id)
        .join(SensorMeasurement, SensorMeasurement.snapshot_id == RawSnapshot.id)
        .join(ExtractedFeature, ExtractedFeature.sensor_measurement_id == SensorMeasurement.id)
        .where(SensorMeasurement.machine_id == m.id)
        .order_by(RawSnapshot.sequence_index.desc(), SensorMeasurement.rms_value.desc())
        .limit(12)
    ).all()

    for tr, rs, sm, ef in rows:
        extra = json.loads(ef.extra_features_json) if ef.extra_features_json else {}
        if not extra.get("is_likely_shutdown"):
            return m, tr, rs, sm, ef

    raise LookupError(f"No active (non-shutdown) feature rows found for '{m.machine_code}'.")


def predict_from_bearing(
    session: Session,
    machine_identifier: int | str,
    model_version: str = "random_forest_cls_v1",
) -> dict[str, Any]:
    """Run real inference using an approved saved Stage 5 model on the latest active snapshot."""
    if model_version not in SUPPORTED_MODELS:
        raise ValueError(f"Unsupported model version '{model_version}'. Choose one of {list(SUPPORTED_MODELS)}.")

    reg = load_registry()
    fcols: list[str] = reg["feature_cols"]
    m, tr, rs, sm, ef = _get_latest_active_feature_row(session, machine_identifier)
    fdict = _extract_feature_dict(ef, sm)
    X = _validate_feature_vector(fdict, fcols)
    artifact = load_artifact(model_version)
    now_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")

    result: dict[str, Any] = {
        "model_version": model_version,
        "algorithm": reg["models"][model_version]["algorithm"],
        "task_type": reg["models"][model_version]["task_type"],
        "machine_id": m.id,
        "machine_code": m.machine_code,
        "run_code": tr.run_code if tr else None,
        "channel_number": sm.channel_number,
        "failure_documented": bool(m.failure_documented),
        "damage_type": m.damage_type,
        "snapshot_id": rs.id,
        "source_member_path": rs.source_member_path,
        "source_file_sha256": rs.file_sha256,
        "measured_at": rs.measured_at.isoformat(sep=" ", timespec="seconds") if rs.measured_at else None,
        "predicted_at_utc": now_utc,
        "data_category": "PREDICTION",
        "risk_level": "inconclusive",
        "risk_score": None,
        "anomaly_score": None,
        "is_anomaly": None,
        "predicted_rul_hours": None,
        "rul_validated": False,
        "explanation": {
            "source": "live_saved_model_inference",
            "top_contributing_features": _compute_contributions(fdict),
        },
        "limitation_note": STAGE5_LIMITATIONS,
    }

    if model_version == "baseline_rule_v1":
        rms_ratio = float(fdict["rms_ratio_to_baseline"])
        kurt = float(fdict["kurtosis"])
        flagged = (rms_ratio >= artifact["rms_ratio_threshold"]) or (kurt >= artifact["kurtosis_threshold"])
        result["is_anomaly"] = bool(flagged)
        result["risk_level"] = "high" if flagged else "normal"
        result["rule_evaluation"] = {
            "rms_ratio_to_baseline": round(rms_ratio, 4),
            "rms_ratio_threshold": artifact["rms_ratio_threshold"],
            "kurtosis": round(kurt, 4),
            "kurtosis_threshold": artifact["kurtosis_threshold"],
        }
    elif model_version == "isolation_forest_v1":
        score = float(-artifact.decision_function(X)[0])
        is_anom = bool(artifact.predict(X)[0] == -1)
        result["anomaly_score"] = round(score, 4)
        result["is_anomaly"] = is_anom
        result["risk_level"] = "moderate" if is_anom else "normal"
        result["score_note"] = "Anomaly score (higher = more unusual relative to healthy baseline). NOT a failure probability."
    elif model_version == "random_forest_cls_v1":
        prob = float(artifact.predict_proba(X)[0, 1])
        iso_art = load_artifact("isolation_forest_v1")
        is_anom = bool(iso_art.predict(X)[0] == -1)
        anom_score = float(-iso_art.decision_function(X)[0])
        result["risk_score"] = round(prob, 4)
        result["anomaly_score"] = round(anom_score, 4)
        result["is_anomaly"] = is_anom
        result["risk_level"] = _risk_level(prob, is_anom)
        # Also include RUL as explicitly caveated indicative estimate when requested on failed bearings
        rul_art = load_artifact("random_forest_rul_v1")
        result["predicted_rul_hours"] = round(float(max(rul_art.predict(X)[0], 0.0)), 1)
        result["rul_validated"] = bool(m.failure_documented)
    elif model_version == "random_forest_rul_v1":
        pred_h = round(float(max(artifact.predict(X)[0], 0.0)), 1)
        result["predicted_rul_hours"] = pred_h
        result["rul_validated"] = bool(m.failure_documented)
        result["risk_level"] = "high" if pred_h < 24 else ("moderate" if pred_h < 72 else "low")
        result["rul_note"] = (
            "Indicative RUL only — NOT a guaranteed failure date. Tree models cannot extrapolate above "
            "training run lifespans (max 341.27 h on IMS_SET_3 fold, MAE 291.97 h)."
        )

    return result


def forecast_from_features(features: dict[str, Any], task: str) -> dict[str, Any]:
    """Run direct inference on a validated 21-feature payload for /api/v1/forecast/*."""
    reg = load_registry()
    fcols: list[str] = reg["feature_cols"]
    X = _validate_feature_vector(features, fcols)
    now_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")

    if task == "anomaly":
        model = load_artifact("isolation_forest_v1")
        score = float(-model.decision_function(X)[0])
        is_anom = bool(model.predict(X)[0] == -1)
        return {
            "task_type": "anomaly_detection",
            "model_version": "isolation_forest_v1",
            "anomaly_score": round(score, 4),
            "is_anomaly": is_anom,
            "score_note": "Anomaly score is NOT a failure probability.",
            "predicted_at_utc": now_utc,
            "limitation_note": STAGE5_LIMITATIONS,
        }
    if task == "classification":
        model = load_artifact("random_forest_cls_v1")
        prob = float(model.predict_proba(X)[0, 1])
        return {
            "task_type": "failure_risk",
            "model_version": "random_forest_cls_v1",
            "failure_risk_score": round(prob, 4),
            "risk_level": _risk_level(prob),
            "predicted_class": int(prob >= 0.50),
            "predicted_at_utc": now_utc,
            "limitation_note": STAGE5_LIMITATIONS,
        }
    if task == "rul":
        model = load_artifact("random_forest_rul_v1")
        rul_h = round(float(max(model.predict(X)[0], 0.0)), 1)
        return {
            "task_type": "rul_estimation",
            "model_version": "random_forest_rul_v1",
            "predicted_rul_hours": rul_h,
            "extrapolation_warning": (
                "Tree regressor cannot extrapolate beyond training lifespans (IMS_SET_3 MAE 291.97 h). "
                "Treat output strictly as an indicative window."
            ),
            "predicted_at_utc": now_utc,
            "limitation_note": STAGE5_LIMITATIONS,
        }
    raise ValueError(f"Unsupported forecast task '{task}'.")

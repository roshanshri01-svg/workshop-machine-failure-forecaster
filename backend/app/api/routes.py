"""Flask REST API blueprint registering all Stage 7 endpoints.

Exposes both the Stage 6 frontend routes (/api/*) and versioned routes (/api/v1/*)
backed strictly by the existing SQLite database and approved Stage 5 Joblib models.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from flask import Blueprint, Response, current_app, jsonify, request
from sqlalchemy import text

from app.services import data_service, inspection_service, ml_service, report_service
from app.utils.validation import parse_positive_int, validate_csv_upload

api_bp = Blueprint("api", __name__)
logger = logging.getLogger(__name__)


def _session():
    return current_app.extensions["db_session_factory"]()


def _error(message: str, status: int) -> tuple[Response, int]:
    return jsonify({"error": message, "status": status}), status


# ---------------------------------------------------------------------------
# System / Health
# ---------------------------------------------------------------------------
@api_bp.get("/api/health")
@api_bp.get("/api/v1/health")
def health() -> tuple[Response, int]:
    session = _session()
    try:
        session.execute(text("SELECT 1"))
        return jsonify({
            "status": "ok",
            "database": "connected",
            "data_policy": current_app.config["DATA_POLICY"],
            "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }), 200
    except Exception:
        logger.exception("Database health check failed")
        return _error("Database connectivity check failed.", 503)
    finally:
        session.close()


@api_bp.get("/api/v1/system/info")
def system_info() -> tuple[Response, int]:
    session = _session()
    try:
        ov = data_service.get_system_overview(session)
        return jsonify({
            "app_name": current_app.config["APP_NAME"],
            "environment": current_app.config["ENV"],
            "data_policy": current_app.config["DATA_POLICY"],
            "supported_models": list(ml_service.SUPPORTED_MODELS),
            "max_upload_mb": current_app.config["MAX_UPLOAD_MB"],
            "overview": ov,
        }), 200
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Dashboard & Analytics
# ---------------------------------------------------------------------------
@api_bp.get("/api/analytics/overview")
@api_bp.get("/api/v1/dashboard/overview")
@api_bp.get("/api/v1/dashboard/metrics")
def dashboard_overview() -> tuple[Response, int]:
    session = _session()
    try:
        return jsonify(data_service.get_system_overview(session)), 200
    finally:
        session.close()


@api_bp.get("/api/v1/dashboard/bearings")
def dashboard_bearings() -> tuple[Response, int]:
    session = _session()
    try:
        return jsonify(data_service.list_predictions(session)), 200
    finally:
        session.close()


@api_bp.get("/api/analytics/models")
def analytics_models() -> tuple[Response, int]:
    session = _session()
    try:
        return jsonify(data_service.list_experiments(session)), 200
    finally:
        session.close()


@api_bp.get("/api/analytics/trends")
def analytics_trends() -> tuple[Response, int]:
    run_code = request.args.get("run_code", "IMS_SET_3")
    metric = request.args.get("metric", "rms")
    if run_code not in ("IMS_SET_1", "IMS_SET_2", "IMS_SET_3"):
        return _error("Invalid run_code. Expected IMS_SET_1, IMS_SET_2, or IMS_SET_3.", 400)
    if metric not in ("rms", "kurtosis", "crest_factor", "spectral_energy"):
        return _error("Invalid metric. Expected rms, kurtosis, crest_factor, or spectral_energy.", 400)
    session = _session()
    try:
        return jsonify(data_service.get_trends(session, run_code=run_code, metric=metric)), 200
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Datasets & CSV Validation Upload
# ---------------------------------------------------------------------------
@api_bp.get("/api/datasets")
def datasets_list() -> tuple[Response, int]:
    session = _session()
    try:
        return jsonify(data_service.list_datasets(session)), 200
    finally:
        session.close()


@api_bp.get("/api/datasets/<int:dataset_id>")
def dataset_detail(dataset_id: int) -> tuple[Response, int]:
    session = _session()
    try:
        ds = data_service.get_dataset(session, dataset_id)
        if ds is None:
            return _error("Dataset not found.", 404)
        return jsonify(ds), 200
    finally:
        session.close()


@api_bp.get("/api/measurements")
def measurements_browse() -> tuple[Response, int]:
    try:
        page = parse_positive_int(request.args.get("page"), default=1, minimum=1, maximum=10000)
        page_size = parse_positive_int(request.args.get("page_size"), default=25, minimum=1, maximum=200)
    except ValueError as exc:
        return _error(str(exc), 400)
    run_code = request.args.get("run_code") or None
    if run_code and run_code not in ("IMS_SET_1", "IMS_SET_2", "IMS_SET_3"):
        return _error("Invalid run_code.", 400)
    search = request.args.get("search") or None
    session = _session()
    try:
        return jsonify(data_service.list_recent_measurements(session, run_code=run_code, search=search, page=page, page_size=page_size)), 200
    finally:
        session.close()


@api_bp.post("/api/datasets/upload")
def upload_csv() -> tuple[Response, int]:
    if "file" not in request.files:
        return _error("Missing 'file' field in multipart upload.", 400)
    f = request.files["file"]
    raw_bytes = f.read()
    try:
        result = validate_csv_upload(f.filename, raw_bytes, current_app.config["MAX_CONTENT_LENGTH"])
        return jsonify(result), 200
    except ValueError as exc:
        return _error(str(exc), 400)


# ---------------------------------------------------------------------------
# Machines / Bearings
# ---------------------------------------------------------------------------
@api_bp.get("/api/machines")
@api_bp.get("/api/v1/bearings")
def bearings_list() -> tuple[Response, int]:
    run_code = request.args.get("run_code") or None
    search = request.args.get("search") or None
    session = _session()
    try:
        return jsonify(data_service.list_machines(session, run_code=run_code, search=search)), 200
    finally:
        session.close()


@api_bp.get("/api/v1/bearings/<bearing_id>")
def bearing_detail(bearing_id: str) -> tuple[Response, int]:
    session = _session()
    try:
        item = data_service.get_machine(session, bearing_id)
        if item is None:
            return _error(f"Bearing '{bearing_id}' not found.", 404)
        return jsonify(item), 200
    finally:
        session.close()


@api_bp.get("/api/machines/<bearing_id>/measurements")
@api_bp.get("/api/v1/bearings/<bearing_id>/history")
def bearing_measurements(bearing_id: str) -> tuple[Response, int]:
    try:
        page = parse_positive_int(request.args.get("page"), default=1, minimum=1, maximum=10000)
        page_size = parse_positive_int(request.args.get("page_size"), default=50, minimum=1, maximum=200)
        ch_raw = request.args.get("channel")
        channel = parse_positive_int(ch_raw, default=1, minimum=1, maximum=8) if ch_raw else None
    except ValueError as exc:
        return _error(str(exc), 400)
    session = _session()
    try:
        res = data_service.get_machine_measurements(session, bearing_id, page=page, page_size=page_size, channel=channel)
        if res is None:
            return _error(f"Bearing '{bearing_id}' not found.", 404)
        return jsonify(res), 200
    finally:
        session.close()


@api_bp.get("/api/machines/<bearing_id>/features")
@api_bp.get("/api/v1/bearings/<bearing_id>/features")
def bearing_features(bearing_id: str) -> tuple[Response, int]:
    try:
        page = parse_positive_int(request.args.get("page"), default=1, minimum=1, maximum=10000)
        page_size = parse_positive_int(request.args.get("page_size"), default=50, minimum=1, maximum=200)
        ch_raw = request.args.get("channel")
        channel = parse_positive_int(ch_raw, default=1, minimum=1, maximum=8) if ch_raw else None
    except ValueError as exc:
        return _error(str(exc), 400)
    session = _session()
    try:
        res = data_service.get_machine_features(session, bearing_id, page=page, page_size=page_size, channel=channel)
        if res is None:
            return _error(f"Bearing '{bearing_id}' not found.", 404)
        return jsonify(res), 200
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Models, Experiments, Predictions & Provenance
# ---------------------------------------------------------------------------
@api_bp.get("/api/v1/models")
def models_list() -> tuple[Response, int]:
    session = _session()
    try:
        return jsonify(data_service.list_models(session)), 200
    finally:
        session.close()


@api_bp.get("/api/v1/models/<model_id>")
def model_detail(model_id: str) -> tuple[Response, int]:
    session = _session()
    try:
        item = data_service.get_model(session, model_id)
        if item is None:
            return _error(f"Model '{model_id}' not found.", 404)
        return jsonify(item), 200
    finally:
        session.close()


@api_bp.get("/api/v1/experiments")
def experiments_list() -> tuple[Response, int]:
    session = _session()
    try:
        return jsonify(data_service.list_experiments(session)), 200
    finally:
        session.close()


@api_bp.get("/api/v1/experiments/<int:experiment_id>")
def experiment_detail(experiment_id: int) -> tuple[Response, int]:
    session = _session()
    try:
        item = data_service.get_experiment(session, experiment_id)
        if item is None:
            return _error("Experiment not found.", 404)
        return jsonify(item), 200
    finally:
        session.close()


@api_bp.get("/api/predictions")
@api_bp.get("/api/v1/predictions")
def predictions_list() -> tuple[Response, int]:
    session = _session()
    try:
        return jsonify(data_service.list_predictions(session)), 200
    finally:
        session.close()


@api_bp.get("/api/v1/predictions/<int:prediction_id>")
def prediction_detail(prediction_id: int) -> tuple[Response, int]:
    session = _session()
    try:
        item = data_service.get_prediction(session, prediction_id)
        if item is None:
            return _error("Prediction not found.", 404)
        return jsonify(item), 200
    finally:
        session.close()


@api_bp.get("/api/v1/bearings/<bearing_id>/predictions")
def bearing_predictions(bearing_id: str) -> tuple[Response, int]:
    session = _session()
    try:
        if data_service.get_machine(session, bearing_id) is None:
            return _error(f"Bearing '{bearing_id}' not found.", 404)
        return jsonify(data_service.list_predictions(session, machine_identifier=bearing_id)), 200
    finally:
        session.close()


@api_bp.post("/api/predictions/run")
def run_prediction() -> tuple[Response, int]:
    payload = request.get_json(silent=True) or {}
    machine_id = payload.get("machine_id")
    model_version = payload.get("model_version", "random_forest_cls_v1")
    if machine_id is None or machine_id == "":
        return _error("'machine_id' is required.", 400)
    session = _session()
    try:
        result = ml_service.predict_from_bearing(session, machine_id, model_version=str(model_version))
        return jsonify(result), 200
    except ValueError as exc:
        return _error(str(exc), 400)
    except LookupError as exc:
        return _error(str(exc), 404)
    except FileNotFoundError:
        logger.exception("Model artifact missing")
        return _error("Requested model artifact is unavailable on server.", 503)
    finally:
        session.close()


def _handle_forecast(task: str) -> tuple[Response, int]:
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("features"), dict):
        return _error("Request JSON must include a 'features' object matching the 21-feature schema.", 400)
    try:
        return jsonify(ml_service.forecast_from_features(payload["features"], task=task)), 200
    except ValueError as exc:
        return _error(str(exc), 400)
    except FileNotFoundError:
        return _error("Model artifact unavailable on server.", 503)


@api_bp.post("/api/v1/forecast/anomaly")
def forecast_anomaly() -> tuple[Response, int]:
    return _handle_forecast("anomaly")


@api_bp.post("/api/v1/forecast/classification")
def forecast_classification() -> tuple[Response, int]:
    return _handle_forecast("classification")


@api_bp.post("/api/v1/forecast/rul")
def forecast_rul() -> tuple[Response, int]:
    return _handle_forecast("rul")


@api_bp.get("/api/v1/provenance/summary")
def provenance_summary() -> tuple[Response, int]:
    session = _session()
    try:
        return jsonify(data_service.get_provenance_summary(session)), 200
    finally:
        session.close()


@api_bp.get("/api/v1/provenance/predictions/<int:prediction_id>")
def provenance_prediction(prediction_id: int) -> tuple[Response, int]:
    session = _session()
    try:
        pred = data_service.get_prediction(session, prediction_id)
        if pred is None:
            return _error("Prediction not found.", 404)
        return jsonify({
            "prediction_id": pred["id"],
            "model_version": pred["model_version"],
            "machine_code": pred["machine_code"],
            "snapshot_id": pred["snapshot_id"],
            "source_member_path": pred["source_member_path"],
            "source_file_sha256": pred["source_file_sha256"],
            "measured_at": pred["measured_at"],
            "failure_documented": pred["failure_documented"],
            "data_policy": "REAL_WORLD_PUBLIC_DATA_ONLY",
        }), 200
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Smart Inspection Planner & Reports Export
# ---------------------------------------------------------------------------
@api_bp.post("/api/inspections/plan")
def inspections_plan() -> tuple[Response, int]:
    payload: dict[str, Any] = request.get_json(silent=True) or {}
    try:
        techs = int(payload.get("technician_count", 0))
        duration = int(payload.get("inspection_duration_minutes", 0))
        shift = float(payload.get("shift_hours", 0))
    except (TypeError, ValueError):
        return _error("technician_count, inspection_duration_minutes, and shift_hours must be numeric.", 400)
    if techs < 1 or techs > 50 or duration < 10 or duration > 480 or shift < 1 or shift > 24:
        return _error("Invalid scheduling parameters (techs: 1–50, duration: 10–480 min, shift: 1–24 h).", 400)

    session = _session()
    try:
        return jsonify(inspection_service.build_inspection_plan(session, techs, duration, shift)), 200
    finally:
        session.close()


@api_bp.get("/api/reports/export")
def export_report() -> Response | tuple[Response, int]:
    fmt = request.args.get("format", "csv").lower()
    scope = request.args.get("scope", "overview").lower()
    model_version = request.args.get("model_version", "random_forest_cls_v1")

    if fmt not in ("csv", "pdf"):
        return _error("Invalid format. Choose 'csv' or 'pdf'.", 400)
    if scope not in ("overview", "models", "provenance"):
        return _error("Invalid scope. Choose 'overview', 'models', or 'provenance'.", 400)
    if model_version not in ml_service.SUPPORTED_MODELS:
        return _error("Unsupported model_version.", 400)

    session = _session()
    try:
        if fmt == "csv":
            fname, content = report_service.generate_csv_report(session, scope=scope, model_version=model_version)
            mime = "text/csv; charset=utf-8"
        else:
            fname, content = report_service.generate_pdf_report(session, scope=scope, model_version=model_version)
            mime = "application/pdf"
        return Response(
            content,
            status=200,
            mimetype=mime,
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )
    except Exception:
        logger.exception("Report generation failed")
        return _error("Failed to generate report.", 500)
    finally:
        session.close()

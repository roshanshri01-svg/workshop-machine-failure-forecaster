"""Read-only SQLAlchemy service layer for authentic NASA IMS records & ML outputs.

Zero mutations, zero fabricated records, zero hardcoded dashboard statistics.
Every returned record traces directly back to SQLite tables.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Dataset,
    Experiment,
    ExtractedFeature,
    IngestionLog,
    Machine,
    ModelVersion,
    Prediction,
    RawSnapshot,
    SensorMeasurement,
    TestRun,
)


def _iso(dt: Any) -> str | None:
    if dt is None:
        return None
    return dt.isoformat(sep=" ", timespec="seconds") if hasattr(dt, "isoformat") else str(dt)


def get_system_overview(session: Session) -> dict[str, Any]:
    datasets = session.scalar(select(func.count(Dataset.id))) or 0
    active_datasets = session.scalar(select(func.count(Dataset.id)).where(Dataset.status == "active")) or 0
    test_runs = session.scalar(select(func.count(TestRun.id))) or 0
    machines = session.scalar(select(func.count(Machine.id))) or 0
    documented_failed = session.scalar(select(func.count(Machine.id)).where(Machine.failure_documented.is_(True))) or 0
    raw_snapshots = session.scalar(select(func.count(RawSnapshot.id))) or 0
    sensor_measurements = session.scalar(select(func.count(SensorMeasurement.id))) or 0
    extracted_features = session.scalar(select(func.count(ExtractedFeature.id))) or 0
    model_versions = session.scalar(select(func.count(ModelVersion.id))) or 0
    experiments = session.scalar(select(func.count(Experiment.id))) or 0
    predictions = session.scalar(select(func.count(Prediction.id))) or 0
    high_or_crit = (
        session.scalar(select(func.count(Prediction.id)).where(Prediction.risk_level.in_(("high", "critical")))) or 0
    )

    return {
        "datasets": datasets,
        "active_datasets": active_datasets,
        "test_runs": test_runs,
        "machines": machines,
        "documented_failed_bearings": documented_failed,
        "non_failed_sibling_bearings": machines - documented_failed,
        "raw_snapshots": raw_snapshots,
        "sensor_measurements": sensor_measurements,
        "extracted_features": extracted_features,
        "model_versions": model_versions,
        "experiments": experiments,
        "predictions": predictions,
        "high_or_critical_alerts": high_or_crit,
        "data_policy": "REAL_WORLD_PUBLIC_DATA_ONLY",
    }


def list_datasets(session: Session) -> list[dict[str, Any]]:
    rows = session.scalars(select(Dataset).order_by(Dataset.id)).all()
    out = []
    for d in rows:
        run_cnt = session.scalar(select(func.count(TestRun.id)).where(TestRun.dataset_id == d.id)) or 0
        m_cnt = session.scalar(select(func.count(Machine.id)).where(Machine.dataset_id == d.id)) or 0
        out.append({
            "id": d.id,
            "dataset_key": d.dataset_key,
            "name": d.name,
            "version": d.version,
            "status": d.status,
            "data_origin": d.data_origin,
            "is_synthetic": bool(d.is_synthetic),
            "source_url": d.source_url,
            "download_url": d.download_url,
            "license_name": d.license_name,
            "citation": d.citation,
            "environment_type": d.environment_type,
            "damage_classification": d.damage_classification,
            "sampling_rate_hz": d.sampling_rate_hz,
            "measurement_units": d.measurement_units,
            "archive_relative_path": d.archive_relative_path,
            "archive_size_bytes": d.archive_size_bytes,
            "archive_sha256": d.archive_sha256,
            "archive_md5": d.archive_md5,
            "limitations": json.loads(d.limitations_json) if d.limitations_json else [],
            "notes": d.notes,
            "test_run_count": run_cnt,
            "machine_count": m_cnt,
        })
    return out


def get_dataset(session: Session, dataset_id: int) -> dict[str, Any] | None:
    d = session.get(Dataset, dataset_id)
    if d is None:
        return None
    runs = session.scalars(select(TestRun).where(TestRun.dataset_id == d.id).order_by(TestRun.id)).all()
    item = next(x for x in list_datasets(session) if x["id"] == d.id)
    item["test_runs"] = [
        {
            "id": r.id,
            "run_code": r.run_code,
            "display_name": r.display_name,
            "operating_rpm": r.operating_rpm,
            "radial_load_n": r.radial_load_n,
            "radial_load_note": r.radial_load_note,
            "sampling_rate_hz": r.sampling_rate_hz,
            "channel_count": r.channel_count,
            "documented_snapshot_count": r.documented_snapshot_count,
            "actual_snapshot_count": r.actual_snapshot_count,
            "discrepancy_note": r.discrepancy_note,
            "start_timestamp": _iso(r.start_timestamp_utc),
            "end_timestamp": _iso(r.end_timestamp_utc),
            "outcome_summary": r.outcome_summary,
        }
        for r in runs
    ]
    return item


def list_machines(session: Session, run_code: str | None = None, search: str | None = None) -> list[dict[str, Any]]:
    stmt = (
        select(Machine, TestRun, Dataset)
        .join(Dataset, Dataset.id == Machine.dataset_id)
        .outerjoin(TestRun, TestRun.id == Machine.test_run_id)
        .order_by(Machine.machine_code)
    )
    if run_code:
        stmt = stmt.where(TestRun.run_code == run_code)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where((Machine.machine_code.ilike(like)) | (Machine.display_name.ilike(like)))

    out = []
    for m, tr, d in session.execute(stmt).all():
        stats = session.execute(
            select(
                func.count(SensorMeasurement.id),
                func.min(SensorMeasurement.rms_value),
                func.avg(SensorMeasurement.rms_value),
                func.max(SensorMeasurement.rms_value),
            ).where(SensorMeasurement.machine_id == m.id)
        ).one()
        out.append({
            "id": m.id,
            "machine_code": m.machine_code,
            "display_name": m.display_name,
            "dataset_key": d.dataset_key,
            "test_run_id": tr.id if tr else None,
            "run_code": tr.run_code if tr else None,
            "operating_rpm": tr.operating_rpm if tr else None,
            "radial_load_note": tr.radial_load_note if tr else None,
            "bearing_model": m.bearing_model,
            "position_label": m.position_label,
            "channels": json.loads(m.channel_mapping_json),
            "damage_type": m.damage_type,
            "damage_origin": m.damage_origin,
            "failure_documented": bool(m.failure_documented),
            "measurement_count": int(stats[0] or 0),
            "rms_min_g": round(float(stats[1]), 5) if stats[1] is not None else None,
            "rms_avg_g": round(float(stats[2]), 5) if stats[2] is not None else None,
            "rms_max_g": round(float(stats[3]), 5) if stats[3] is not None else None,
            "temperature_c": None,
            "motor_current_a": None,
            "notes": m.notes,
        })
    return out


def get_machine(session: Session, identifier: str | int) -> dict[str, Any] | None:
    if isinstance(identifier, int) or (isinstance(identifier, str) and identifier.isdigit()):
        m = session.get(Machine, int(identifier))
    else:
        m = session.scalar(select(Machine).where(Machine.machine_code == identifier))
    if m is None:
        return None
    matches = [x for x in list_machines(session) if x["id"] == m.id]
    return matches[0] if matches else None


def get_machine_measurements(
    session: Session,
    identifier: str | int,
    page: int = 1,
    page_size: int = 50,
    channel: int | None = None,
) -> dict[str, Any] | None:
    m = get_machine(session, identifier)
    if m is None:
        return None

    base = (
        select(SensorMeasurement, RawSnapshot)
        .join(RawSnapshot, RawSnapshot.id == SensorMeasurement.snapshot_id)
        .where(SensorMeasurement.machine_id == m["id"])
    )
    cnt_stmt = select(func.count(SensorMeasurement.id)).where(SensorMeasurement.machine_id == m["id"])
    if channel is not None:
        base = base.where(SensorMeasurement.channel_number == channel)
        cnt_stmt = cnt_stmt.where(SensorMeasurement.channel_number == channel)

    total = session.scalar(cnt_stmt) or 0
    rows = session.execute(
        base.order_by(SensorMeasurement.sequence_index.asc(), SensorMeasurement.channel_number.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return {
        "machine": m,
        "page": page,
        "page_size": page_size,
        "total": int(total),
        "total_pages": max(1, (int(total) + page_size - 1) // page_size),
        "data_category": "MEASURED",
        "items": [
            {
                "id": sm.id,
                "snapshot_id": rs.id,
                "source_member_path": rs.source_member_path,
                "file_sha256": rs.file_sha256,
                "sequence_index": sm.sequence_index,
                "measured_at": _iso(sm.measured_at),
                "channel_number": sm.channel_number,
                "axis_label": sm.axis_label,
                "measurement_unit": sm.measurement_unit,
                "sample_count": sm.sample_count,
                "null_count": sm.null_count,
                "rms_value": sm.rms_value,
                "std_value": sm.std_value,
                "mean_value": sm.mean_value,
                "peak_abs_value": sm.peak_abs_value,
                "min_value": sm.min_value,
                "max_value": sm.max_value,
                "first_raw_value": sm.first_raw_value,
                "last_raw_value": sm.last_raw_value,
                "temperature_c": sm.temperature_c,
                "motor_current_a": sm.motor_current_a,
            }
            for sm, rs in rows
        ],
    }


def get_machine_features(
    session: Session,
    identifier: str | int,
    page: int = 1,
    page_size: int = 50,
    channel: int | None = None,
) -> dict[str, Any] | None:
    m = get_machine(session, identifier)
    if m is None:
        return None

    base = (
        select(ExtractedFeature, SensorMeasurement, RawSnapshot)
        .join(SensorMeasurement, SensorMeasurement.id == ExtractedFeature.sensor_measurement_id)
        .join(RawSnapshot, RawSnapshot.id == SensorMeasurement.snapshot_id)
        .where(SensorMeasurement.machine_id == m["id"])
    )
    cnt_stmt = (
        select(func.count(ExtractedFeature.id))
        .join(SensorMeasurement, SensorMeasurement.id == ExtractedFeature.sensor_measurement_id)
        .where(SensorMeasurement.machine_id == m["id"])
    )
    if channel is not None:
        base = base.where(SensorMeasurement.channel_number == channel)
        cnt_stmt = cnt_stmt.where(SensorMeasurement.channel_number == channel)

    total = session.scalar(cnt_stmt) or 0
    rows = session.execute(
        base.order_by(SensorMeasurement.sequence_index.asc(), SensorMeasurement.channel_number.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return {
        "machine": m,
        "page": page,
        "page_size": page_size,
        "total": int(total),
        "total_pages": max(1, (int(total) + page_size - 1) // page_size),
        "data_category": "CALCULATED",
        "items": [
            {
                "id": ef.id,
                "sensor_measurement_id": sm.id,
                "snapshot_id": rs.id,
                "sequence_index": sm.sequence_index,
                "measured_at": _iso(sm.measured_at),
                "channel_number": sm.channel_number,
                "preprocessing_version": ef.preprocessing_version,
                "kurtosis": ef.kurtosis,
                "skewness": ef.skewness,
                "crest_factor": ef.crest_factor,
                "shape_factor": ef.shape_factor,
                "impulse_factor": ef.impulse_factor,
                "peak_to_peak": ef.peak_to_peak,
                "energy": ef.energy,
                "dominant_freq_hz": ef.dominant_freq_hz,
                "spectral_energy": ef.spectral_energy,
                "spectral_centroid_hz": ef.spectral_centroid_hz,
                "extra": json.loads(ef.extra_features_json) if ef.extra_features_json else {},
            }
            for ef, sm, rs in rows
        ],
    }


def list_recent_measurements(
    session: Session,
    run_code: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> dict[str, Any]:
    stmt = (
        select(SensorMeasurement, RawSnapshot, Machine, TestRun)
        .join(RawSnapshot, RawSnapshot.id == SensorMeasurement.snapshot_id)
        .join(Machine, Machine.id == SensorMeasurement.machine_id)
        .join(TestRun, TestRun.id == RawSnapshot.test_run_id)
    )
    cnt_stmt = (
        select(func.count(SensorMeasurement.id))
        .join(RawSnapshot, RawSnapshot.id == SensorMeasurement.snapshot_id)
        .join(Machine, Machine.id == SensorMeasurement.machine_id)
        .join(TestRun, TestRun.id == RawSnapshot.test_run_id)
    )
    if run_code:
        stmt = stmt.where(TestRun.run_code == run_code)
        cnt_stmt = cnt_stmt.where(TestRun.run_code == run_code)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(Machine.machine_code.ilike(like))
        cnt_stmt = cnt_stmt.where(Machine.machine_code.ilike(like))

    total = session.scalar(cnt_stmt) or 0
    rows = session.execute(
        stmt.order_by(RawSnapshot.measured_at.desc(), Machine.machine_code.asc(), SensorMeasurement.channel_number.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return {
        "page": page,
        "page_size": page_size,
        "total": int(total),
        "total_pages": max(1, (int(total) + page_size - 1) // page_size),
        "data_category": "MEASURED",
        "items": [
            {
                "id": sm.id,
                "snapshot_id": rs.id,
                "source_member_path": rs.source_member_path,
                "machine_code": m.machine_code,
                "run_code": tr.run_code,
                "measured_at": _iso(sm.measured_at),
                "channel_number": sm.channel_number,
                "rms_value": round(sm.rms_value, 5) if sm.rms_value is not None else None,
                "peak_abs_value": round(sm.peak_abs_value, 5) if sm.peak_abs_value is not None else None,
                "temperature_c": sm.temperature_c,
                "motor_current_a": sm.motor_current_a,
            }
            for sm, rs, m, tr in rows
        ],
    }


def list_models(session: Session) -> list[dict[str, Any]]:
    rows = session.scalars(select(ModelVersion).order_by(ModelVersion.id)).all()
    out = []
    for mv in rows:
        exp_cnt = session.scalar(select(func.count(Experiment.id)).where(Experiment.model_version_id == mv.id)) or 0
        out.append({
            "id": mv.id,
            "version_tag": mv.version_tag,
            "algorithm": mv.algorithm,
            "task_type": mv.task_type,
            "dataset_key": mv.dataset_key,
            "preprocessing_version": mv.preprocessing_version,
            "split_strategy": mv.split_strategy,
            "feature_names": json.loads(mv.feature_names_json) if mv.feature_names_json else [],
            "hyperparameters": json.loads(mv.hyperparameters_json) if mv.hyperparameters_json else {},
            "artifact_relative_path": mv.artifact_relative_path,
            "limitations": mv.limitations,
            "is_active": bool(mv.is_active),
            "trained_at_utc": _iso(mv.trained_at_utc),
            "experiment_count": exp_cnt,
        })
    return out


def get_model(session: Session, identifier: str | int) -> dict[str, Any] | None:
    if isinstance(identifier, int) or (isinstance(identifier, str) and identifier.isdigit()):
        mv = session.get(ModelVersion, int(identifier))
    else:
        mv = session.scalar(select(ModelVersion).where(ModelVersion.version_tag == identifier))
    if mv is None:
        return None
    item = next(x for x in list_models(session) if x["id"] == mv.id)
    item["experiments"] = list_experiments(session, model_version_id=mv.id)
    return item


def list_experiments(session: Session, model_version_id: int | None = None) -> list[dict[str, Any]]:
    stmt = (
        select(Experiment, ModelVersion)
        .join(ModelVersion, ModelVersion.id == Experiment.model_version_id)
        .order_by(Experiment.id)
    )
    if model_version_id is not None:
        stmt = stmt.where(Experiment.model_version_id == model_version_id)

    return [
        {
            "id": e.id,
            "model_version_id": mv.id,
            "model_version": mv.version_tag,
            "task_type": mv.task_type,
            "experiment_name": e.experiment_name,
            "test_scope": e.test_scope,
            "precision": e.precision,
            "recall": e.recall,
            "f1_score": e.f1_score,
            "confusion_matrix": json.loads(e.confusion_matrix_json) if e.confusion_matrix_json else None,
            "false_alarms_per_day": e.false_alarms_per_day,
            "prediction_lead_time_hours": e.prediction_lead_time_hours,
            "rul_mae_hours": e.rul_mae_hours,
            "rul_rmse_hours": e.rul_rmse_hours,
            "notes": e.notes,
            "evaluated_at_utc": _iso(e.evaluated_at_utc),
        }
        for e, mv in session.execute(stmt).all()
    ]


def get_experiment(session: Session, experiment_id: int) -> dict[str, Any] | None:
    rows = [e for e in list_experiments(session) if e["id"] == experiment_id]
    return rows[0] if rows else None


def _serialize_prediction(p: Prediction, mv: ModelVersion, m: Machine, tr: TestRun | None, rs: RawSnapshot | None) -> dict[str, Any]:
    expl = json.loads(p.explanation_json) if p.explanation_json else {}
    return {
        "id": p.id,
        "model_version_id": mv.id,
        "model_version": mv.version_tag,
        "task_type": mv.task_type,
        "machine_id": m.id,
        "machine_code": m.machine_code,
        "run_code": tr.run_code if tr else None,
        "failure_documented": bool(m.failure_documented),
        "damage_type": m.damage_type,
        "snapshot_id": rs.id if rs else None,
        "source_member_path": rs.source_member_path if rs else None,
        "source_file_sha256": rs.file_sha256 if rs else None,
        "measured_at": _iso(rs.measured_at) if rs else None,
        "risk_level": p.risk_level,
        "risk_score": p.risk_score,
        "anomaly_score": p.anomaly_score,
        "is_anomaly": p.is_anomaly,
        "predicted_rul_hours": p.predicted_rul_hours,
        "rul_validated": bool(m.failure_documented),
        "explanation": expl,
        "limitation_note": p.limitation_note,
        "predicted_at_utc": _iso(p.predicted_at_utc),
        "data_category": "PREDICTION",
    }


def list_predictions(session: Session, machine_identifier: str | int | None = None) -> list[dict[str, Any]]:
    stmt = (
        select(Prediction, ModelVersion, Machine, TestRun, RawSnapshot)
        .join(ModelVersion, ModelVersion.id == Prediction.model_version_id)
        .join(Machine, Machine.id == Prediction.machine_id)
        .outerjoin(TestRun, TestRun.id == Machine.test_run_id)
        .outerjoin(RawSnapshot, RawSnapshot.id == Prediction.snapshot_id)
        .order_by(Machine.machine_code.asc(), Prediction.id.desc())
    )
    if machine_identifier is not None:
        if isinstance(machine_identifier, int) or (isinstance(machine_identifier, str) and machine_identifier.isdigit()):
            stmt = stmt.where(Machine.id == int(machine_identifier))
        else:
            stmt = stmt.where(Machine.machine_code == machine_identifier)
    return [_serialize_prediction(*row) for row in session.execute(stmt).all()]


def get_prediction(session: Session, prediction_id: int) -> dict[str, Any] | None:
    row = session.execute(
        select(Prediction, ModelVersion, Machine, TestRun, RawSnapshot)
        .join(ModelVersion, ModelVersion.id == Prediction.model_version_id)
        .join(Machine, Machine.id == Prediction.machine_id)
        .outerjoin(TestRun, TestRun.id == Machine.test_run_id)
        .outerjoin(RawSnapshot, RawSnapshot.id == Prediction.snapshot_id)
        .where(Prediction.id == prediction_id)
    ).first()
    return _serialize_prediction(*row) if row else None


def get_provenance_summary(session: Session) -> dict[str, Any]:
    datasets = list_datasets(session)
    logs = session.scalars(select(IngestionLog).order_by(IngestionLog.id)).all()
    unlinked = (
        session.scalar(select(func.count(Prediction.id)).where(Prediction.snapshot_id.is_(None))) or 0
    )
    return {
        "policy": "REAL_WORLD_PUBLIC_DATA_ONLY",
        "datasets": datasets,
        "ingestion_logs": [
            {
                "id": lg.id,
                "dataset_id": lg.dataset_id,
                "script_name": lg.script_name,
                "script_version": lg.script_version,
                "source_checksum_sha256": lg.source_checksum_sha256,
                "snapshots_processed": lg.snapshots_processed,
                "measurements_inserted": lg.measurements_inserted,
                "records_skipped_existing": lg.records_skipped_existing,
                "parse_errors": lg.parse_errors,
                "status": lg.status,
                "details": lg.details,
                "finished_at_utc": _iso(lg.finished_at_utc),
            }
            for lg in logs
        ],
        "predictions_without_snapshot_link": int(unlinked),
    }


def get_trends(
    session: Session,
    run_code: str = "IMS_SET_3",
    metric: str = "rms",
    max_points_per_bearing: int = 180,
) -> dict[str, Any]:
    """Return downsampled authentic measurement/feature series for responsive Chart.js plots.

    Preserves exact real observations (no interpolation or synthetic smoothing).
    """
    allowed_metrics = {"rms", "kurtosis", "crest_factor", "spectral_energy"}
    metric_key = metric if metric in allowed_metrics else "rms"

    stmt = (
        select(
            Machine.machine_code,
            Machine.failure_documented,
            Machine.damage_type,
            RawSnapshot.sequence_index,
            SensorMeasurement.rms_value,
            ExtractedFeature.kurtosis,
            ExtractedFeature.crest_factor,
            ExtractedFeature.spectral_energy,
            ExtractedFeature.extra_features_json,
        )
        .join(SensorMeasurement, SensorMeasurement.machine_id == Machine.id)
        .join(RawSnapshot, RawSnapshot.id == SensorMeasurement.snapshot_id)
        .join(TestRun, TestRun.id == RawSnapshot.test_run_id)
        .join(ExtractedFeature, ExtractedFeature.sensor_measurement_id == SensorMeasurement.id)
        .where(TestRun.run_code == run_code)
        .order_by(Machine.machine_code, RawSnapshot.sequence_index, SensorMeasurement.channel_number)
    )

    buckets: dict[str, dict[str, Any]] = {}
    for mc, failed, dmg, seq, rms, kurt, cf, spec_en, extra_raw in session.execute(stmt).all():
        extra = json.loads(extra_raw) if extra_raw else {}
        if extra.get("is_likely_shutdown"):
            continue
        val = {"rms": rms, "kurtosis": kurt, "crest_factor": cf, "spectral_energy": spec_en}[metric_key]
        if val is None:
            continue
        b = buckets.setdefault(mc, {"failure_documented": bool(failed), "damage_type": dmg, "seq_map": {}})
        x_hr = extra.get("active_runtime_hours", seq / 6.0)
        entry = b["seq_map"].setdefault(int(seq), {"x": round(float(x_hr), 2), "vals": []})
        entry["vals"].append(float(val))

    series = []
    for mc, info in sorted(buckets.items()):
        ordered = [info["seq_map"][k] for k in sorted(info["seq_map"])]
        step = max(1, len(ordered) // max_points_per_bearing)
        sampled = ordered[::step]
        # Always include final active observation so end-of-test peak is never clipped
        if ordered and sampled[-1] is not ordered[-1]:
            sampled.append(ordered[-1])
        label = f"{mc} ({info['damage_type']})" if info["failure_documented"] else mc
        series.append({
            "machine_code": mc,
            "label": label,
            "failure_documented": info["failure_documented"],
            "points": [{"x": pt["x"], "y": round(sum(pt["vals"]) / len(pt["vals"]), 5)} for pt in sampled],
        })

    units = {
        "rms": "g",
        "kurtosis": "dimensionless (Pearson)",
        "crest_factor": "ratio (Peak/RMS)",
        "spectral_energy": "g^2",
    }
    return {
        "run_code": run_code,
        "metric": metric_key,
        "unit": units[metric_key],
        "data_category": "MEASURED" if metric_key == "rms" else "CALCULATED",
        "shutdown_snapshots_excluded": True,
        "series": series,
    }

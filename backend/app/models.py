"""Relational ORM schema for Workshop Machine Failure Forecaster.

Strictly enforces:
- Zero synthetic data (CHECK constraint + origin enum)
- Full provenance traceability back to immutable raw archives
- Clear separation of measured data, calculated features, and ML predictions
- Multi-dataset extensibility (NASA IMS active now; PRONOSTIA/Paderborn later)
- NULL preservation for unavailable measurements (never invented)
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Dataset(Base):
    """Dataset metadata, source URL, licensing, checksums, and authenticity flags."""

    __tablename__ = "datasets"
    __table_args__ = (
        CheckConstraint(
            "data_origin IN ('authentic_public_dataset', 'validated_user_upload')",
            name="ck_datasets_origin_authentic",
        ),
        CheckConstraint("NOT is_synthetic", name="ck_datasets_no_synthetic"),
        CheckConstraint(
            "status IN ('active', 'registered_pending_upstream', 'hold_security_review', 'archived')",
            name="ck_datasets_status_valid",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False, default="1.0")
    data_origin: Mapped[str] = mapped_column(String(40), nullable=False, default="authentic_public_dataset")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="active")

    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    download_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    license_name: Mapped[str] = mapped_column(String(255), nullable=False)
    citation: Mapped[str] = mapped_column(Text, nullable=False)

    environment_type: Mapped[str] = mapped_column(String(120), nullable=False)
    damage_classification: Mapped[str] = mapped_column(String(120), nullable=False)
    collection_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    sampling_rate_hz: Mapped[float | None] = mapped_column(Float, nullable=True)
    measurement_units: Mapped[str | None] = mapped_column(String(120), nullable=True)

    archive_relative_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    archive_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    archive_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    archive_md5: Mapped[str | None] = mapped_column(String(32), nullable=True)

    limitations_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    test_runs: Mapped[list[TestRun]] = relationship(back_populates="dataset", cascade="all, delete-orphan")
    machines: Mapped[list[Machine]] = relationship(back_populates="dataset", cascade="all, delete-orphan")
    ingestion_logs: Mapped[list[IngestionLog]] = relationship(back_populates="dataset", cascade="all, delete-orphan")


class TestRun(Base):
    """Logical experiment / endurance test session (e.g., NASA IMS Set 1, Set 2, Set 3)."""

    __tablename__ = "test_runs"
    __table_args__ = (
        UniqueConstraint("dataset_id", "run_code", name="uq_test_runs_dataset_code"),
        CheckConstraint("channel_count > 0", name="ck_test_runs_channel_count_pos"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    run_code: Mapped[str] = mapped_column(String(64), nullable=False)
    display_name: Mapped[str] = mapped_column(String(150), nullable=False)
    archive_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    internal_folder_prefix: Mapped[str | None] = mapped_column(String(255), nullable=True)

    operating_rpm: Mapped[float | None] = mapped_column(Float, nullable=True)
    radial_load_n: Mapped[float | None] = mapped_column(Float, nullable=True)
    radial_load_note: Mapped[str | None] = mapped_column(String(120), nullable=True)
    sampling_rate_hz: Mapped[float | None] = mapped_column(Float, nullable=True)
    nominal_interval_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    channel_count: Mapped[int] = mapped_column(Integer, nullable=False)

    documented_snapshot_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actual_snapshot_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    discrepancy_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    start_timestamp_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_timestamp_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_run_to_failure: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    outcome_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    dataset: Mapped[Dataset] = relationship(back_populates="test_runs")
    machines: Mapped[list[Machine]] = relationship(back_populates="test_run", cascade="all, delete-orphan")
    raw_snapshots: Mapped[list[RawSnapshot]] = relationship(back_populates="test_run", cascade="all, delete-orphan")


class Machine(Base):
    """Individual machine/bearing identifier within a verified dataset test run."""

    __tablename__ = "machines"
    __table_args__ = (
        UniqueConstraint("dataset_id", "machine_code", name="uq_machines_dataset_code"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    test_run_id: Mapped[int | None] = mapped_column(ForeignKey("test_runs.id", ondelete="CASCADE"), nullable=True, index=True)

    machine_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(150), nullable=False)
    component_type: Mapped[str] = mapped_column(String(80), nullable=False, default="rolling_element_bearing")
    bearing_model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    position_label: Mapped[str | None] = mapped_column(String(80), nullable=True)
    channel_mapping_json: Mapped[str] = mapped_column(Text, nullable=False)

    damage_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    damage_origin: Mapped[str] = mapped_column(String(120), nullable=False)
    failure_documented: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    dataset: Mapped[Dataset] = relationship(back_populates="machines")
    test_run: Mapped[TestRun | None] = relationship(back_populates="machines")
    sensor_measurements: Mapped[list[SensorMeasurement]] = relationship(back_populates="machine", cascade="all, delete-orphan")
    predictions: Mapped[list[Prediction]] = relationship(back_populates="machine", cascade="all, delete-orphan")


class RawSnapshot(Base):
    """Exact catalog of every original immutable snapshot file (e.g., all 9,464 NASA IMS files)."""

    __tablename__ = "raw_snapshots"
    __table_args__ = (
        UniqueConstraint("test_run_id", "source_member_path", name="uq_raw_snapshots_run_member"),
        UniqueConstraint("test_run_id", "sequence_index", name="uq_raw_snapshots_run_seq"),
        CheckConstraint("sequence_index >= 0", name="ck_raw_snapshots_seq_nonneg"),
        CheckConstraint("row_count >= 0", name="ck_raw_snapshots_rows_nonneg"),
        CheckConstraint("missing_value_count >= 0", name="ck_raw_snapshots_missing_nonneg"),
        CheckConstraint("parse_error_count >= 0", name="ck_raw_snapshots_errors_nonneg"),
        Index("ix_raw_snapshots_run_ts", "test_run_id", "measured_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    test_run_id: Mapped[int] = mapped_column(ForeignKey("test_runs.id", ondelete="CASCADE"), nullable=False, index=True)

    sequence_index: Mapped[int] = mapped_column(Integer, nullable=False)
    source_filename: Mapped[str] = mapped_column(String(120), nullable=False)
    source_archive_path: Mapped[str] = mapped_column(String(500), nullable=False)
    source_member_path: Mapped[str] = mapped_column(String(500), nullable=False)

    # Original wall-clock timestamp encoded in the source filename (NULL if unavailable in future datasets)
    measured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True, index=True)
    seconds_since_prev_snapshot: Mapped[float | None] = mapped_column(Float, nullable=True)

    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    channel_count: Mapped[int] = mapped_column(Integer, nullable=False)
    missing_value_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    parse_error_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Verbatim unmodified first and last ASCII lines from the source file for direct traceability
    first_raw_line: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_raw_line: Mapped[str | None] = mapped_column(Text, nullable=True)
    ingested_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    test_run: Mapped[TestRun] = relationship(back_populates="raw_snapshots")
    sensor_measurements: Mapped[list[SensorMeasurement]] = relationship(back_populates="snapshot", cascade="all, delete-orphan")
    waveform_samples: Mapped[list[RawWaveformSample]] = relationship(back_populates="snapshot", cascade="all, delete-orphan")


class SensorMeasurement(Base):
    """Per-snapshot, per-channel original measurement record traceable to RawSnapshot.

    Stores exact raw signal summary values computed deterministically from unmodified
    source samples without imputation or alteration, plus NULL-capable columns for
    future multi-sensor datasets (temperature, motor current, load).
    """

    __tablename__ = "sensor_measurements"
    __table_args__ = (
        UniqueConstraint("snapshot_id", "channel_number", name="uq_sensor_meas_snap_ch"),
        CheckConstraint("channel_number > 0", name="ck_sensor_meas_ch_pos"),
        CheckConstraint("sample_count >= 0", name="ck_sensor_meas_samples_nonneg"),
        CheckConstraint("null_count >= 0", name="ck_sensor_meas_nulls_nonneg"),
        Index("ix_sensor_meas_machine_ts", "machine_id", "measured_at"),
        Index("ix_sensor_meas_machine_seq", "machine_id", "sequence_index"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    snapshot_id: Mapped[int] = mapped_column(ForeignKey("raw_snapshots.id", ondelete="CASCADE"), nullable=False, index=True)
    machine_id: Mapped[int] = mapped_column(ForeignKey("machines.id", ondelete="CASCADE"), nullable=False, index=True)

    channel_number: Mapped[int] = mapped_column(Integer, nullable=False)
    axis_label: Mapped[str | None] = mapped_column(String(32), nullable=True)
    sensor_type: Mapped[str] = mapped_column(String(64), nullable=False, default="accelerometer")
    measurement_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)

    sequence_index: Mapped[int] = mapped_column(Integer, nullable=False)
    measured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=False), nullable=True)

    sample_count: Mapped[int] = mapped_column(Integer, nullable=False)
    null_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Exact raw first/last reading from the unmodified source file
    first_raw_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_raw_value: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Deterministic per-snapshot raw signal bounds/moments (NULL if all source samples missing)
    min_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    mean_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    std_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    rms_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    peak_abs_value: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Optional non-vibration sensors for future datasets (preserved NULL for NASA IMS)
    temperature_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    motor_current_a: Mapped[float | None] = mapped_column(Float, nullable=True)

    snapshot: Mapped[RawSnapshot] = relationship(back_populates="sensor_measurements")
    machine: Mapped[Machine] = relationship(back_populates="sensor_measurements")
    extracted_features: Mapped[list[ExtractedFeature]] = relationship(back_populates="sensor_measurement", cascade="all, delete-orphan")


class RawWaveformSample(Base):
    """Optional sample-level raw readings table for CSV uploads or targeted snapshot drill-down.

    Bulk NASA IMS waveforms (193.8M rows) remain preserved unmodified in their verified
    official archive (IMS.zip) and are referenced by RawSnapshot SHA-256 + member path
    to avoid multi-gigabyte relational DB bloat while guaranteeing 100% lossless traceability.
    """

    __tablename__ = "raw_waveform_samples"
    __table_args__ = (
        UniqueConstraint("snapshot_id", "channel_number", "sample_index", name="uq_raw_sample_pos"),
        Index("ix_raw_waveform_snap_ch", "snapshot_id", "channel_number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    snapshot_id: Mapped[int] = mapped_column(ForeignKey("raw_snapshots.id", ondelete="CASCADE"), nullable=False, index=True)
    channel_number: Mapped[int] = mapped_column(Integer, nullable=False)
    sample_index: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_value: Mapped[float | None] = mapped_column(Float, nullable=True)


    snapshot: Mapped[RawSnapshot] = relationship(back_populates="waveform_samples")


class ExtractedFeature(Base):
    """Calculated statistical and frequency-domain features (populated in Stage 4).

    Strictly separated from measured data and tagged with preprocessing_version.
    """

    __tablename__ = "extracted_features"
    __table_args__ = (
        UniqueConstraint("sensor_measurement_id", "preprocessing_version", name="uq_features_meas_ver"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sensor_measurement_id: Mapped[int] = mapped_column(
        ForeignKey("sensor_measurements.id", ondelete="CASCADE"), nullable=False, index=True
    )
    preprocessing_version: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    kurtosis: Mapped[float | None] = mapped_column(Float, nullable=True)
    skewness: Mapped[float | None] = mapped_column(Float, nullable=True)
    crest_factor: Mapped[float | None] = mapped_column(Float, nullable=True)
    shape_factor: Mapped[float | None] = mapped_column(Float, nullable=True)
    impulse_factor: Mapped[float | None] = mapped_column(Float, nullable=True)
    peak_to_peak: Mapped[float | None] = mapped_column(Float, nullable=True)
    energy: Mapped[float | None] = mapped_column(Float, nullable=True)
    dominant_freq_hz: Mapped[float | None] = mapped_column(Float, nullable=True)
    spectral_energy: Mapped[float | None] = mapped_column(Float, nullable=True)
    spectral_centroid_hz: Mapped[float | None] = mapped_column(Float, nullable=True)
    extra_features_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    computed_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    sensor_measurement: Mapped[SensorMeasurement] = relationship(back_populates="extracted_features")


class ModelVersion(Base):
    """Versioned ML models, training provenance, split policy, and limitations (Stage 5)."""

    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version_tag: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    algorithm: Mapped[str] = mapped_column(String(100), nullable=False)
    task_type: Mapped[str] = mapped_column(String(64), nullable=False)  # anomaly_detection, failure_risk, rul_estimation
    dataset_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    preprocessing_version: Mapped[str] = mapped_column(String(64), nullable=False)
    split_strategy: Mapped[str] = mapped_column(Text, nullable=False)
    feature_names_json: Mapped[str] = mapped_column(Text, nullable=False)
    hyperparameters_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    artifact_relative_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    limitations: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    trained_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    experiments: Mapped[list[Experiment]] = relationship(back_populates="model_version", cascade="all, delete-orphan")
    predictions: Mapped[list[Prediction]] = relationship(back_populates="model_version", cascade="all, delete-orphan")


class Experiment(Base):
    """Authentic ML evaluation results — NULL where a metric is not applicable/supported."""

    __tablename__ = "experiments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    experiment_name: Mapped[str] = mapped_column(String(150), nullable=False)
    test_scope: Mapped[str] = mapped_column(Text, nullable=False)

    precision: Mapped[float | None] = mapped_column(Float, nullable=True)
    recall: Mapped[float | None] = mapped_column(Float, nullable=True)
    f1_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    confusion_matrix_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    false_alarms_per_day: Mapped[float | None] = mapped_column(Float, nullable=True)
    prediction_lead_time_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    rul_mae_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    rul_rmse_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    evaluated_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    model_version: Mapped[ModelVersion] = relationship(back_populates="experiments")


class Prediction(Base):
    """Stored model inference outputs clearly distinguished from measured data."""

    __tablename__ = "predictions"
    __table_args__ = (
        CheckConstraint(
            "risk_level IN ('normal', 'low', 'moderate', 'high', 'critical', 'inconclusive')",
            name="ck_predictions_risk_level",
        ),
        Index("ix_predictions_machine_time", "machine_id", "predicted_at_utc"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    machine_id: Mapped[int] = mapped_column(ForeignKey("machines.id", ondelete="CASCADE"), nullable=False, index=True)
    snapshot_id: Mapped[int | None] = mapped_column(ForeignKey("raw_snapshots.id", ondelete="SET NULL"), nullable=True, index=True)

    risk_level: Mapped[str] = mapped_column(String(32), nullable=False)
    risk_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    anomaly_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_anomaly: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    predicted_rul_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    explanation_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    limitation_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    predicted_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    model_version: Mapped[ModelVersion] = relationship(back_populates="predictions")
    machine: Mapped[Machine] = relationship(back_populates="predictions")
    recommendations: Mapped[list[InspectionRecommendation]] = relationship(back_populates="prediction", cascade="all, delete-orphan")


class InspectionRecommendation(Base):
    """Inspection prioritization linked to validated predictions.

    Explicitly separates model-derived urgency from user-entered scheduling assumptions.
    """

    __tablename__ = "inspection_recommendations"
    __table_args__ = (
        CheckConstraint("priority_rank >= 1", name="ck_inspection_priority_pos"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    prediction_id: Mapped[int] = mapped_column(ForeignKey("predictions.id", ondelete="CASCADE"), nullable=False, index=True)
    priority_rank: Mapped[int] = mapped_column(Integer, nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    urgency_window_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    user_assumptions_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_user_assumption: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    prediction: Mapped[Prediction] = relationship(back_populates="recommendations")


class IngestionLog(Base):
    """Immutable audit log of authentic dataset ingestion runs."""

    __tablename__ = "ingestion_logs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('started', 'completed', 'failed')",
            name="ck_ingestion_logs_status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    script_name: Mapped[str] = mapped_column(String(120), nullable=False)
    script_version: Mapped[str] = mapped_column(String(40), nullable=False)
    source_checksum_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)

    snapshots_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    measurements_inserted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_skipped_existing: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    parse_errors: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="started")
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    finished_at_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    dataset: Mapped[Dataset] = relationship(back_populates="ingestion_logs")

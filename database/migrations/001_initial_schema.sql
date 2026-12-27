-- Workshop Machine Failure Forecaster — Initial Relational Schema (001)
-- Portable DDL reference matching backend/app/models.py (SQLite & PostgreSQL).
-- Zero synthetic data is permitted by table CHECK constraints.

CREATE TABLE IF NOT EXISTS datasets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_key VARCHAR(64) NOT NULL UNIQUE,
    name VARCHAR(200) NOT NULL,
    version VARCHAR(64) NOT NULL DEFAULT '1.0',
    data_origin VARCHAR(40) NOT NULL DEFAULT 'authentic_public_dataset'
        CHECK (data_origin IN ('authentic_public_dataset', 'validated_user_upload')),
    is_synthetic BOOLEAN NOT NULL DEFAULT 0 CHECK (is_synthetic = 0),
    status VARCHAR(40) NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'registered_pending_upstream', 'hold_security_review', 'archived')),
    source_url VARCHAR(500),
    download_url VARCHAR(500),
    license_name VARCHAR(255) NOT NULL,
    citation TEXT NOT NULL,
    environment_type VARCHAR(120) NOT NULL,
    damage_classification VARCHAR(120) NOT NULL,
    collection_details TEXT,
    sampling_rate_hz DOUBLE PRECISION,
    measurement_units VARCHAR(120),
    archive_relative_path VARCHAR(500),
    archive_size_bytes BIGINT,
    archive_sha256 VARCHAR(64),
    archive_md5 VARCHAR(32),
    limitations_json TEXT,
    notes TEXT,
    created_at_utc TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS test_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    run_code VARCHAR(64) NOT NULL,
    display_name VARCHAR(150) NOT NULL,
    archive_filename VARCHAR(255) NOT NULL,
    internal_folder_prefix VARCHAR(255),
    operating_rpm DOUBLE PRECISION,
    radial_load_n DOUBLE PRECISION,
    radial_load_note VARCHAR(120),
    sampling_rate_hz DOUBLE PRECISION,
    nominal_interval_sec INTEGER,
    channel_count INTEGER NOT NULL CHECK (channel_count > 0),
    documented_snapshot_count INTEGER,
    actual_snapshot_count INTEGER NOT NULL DEFAULT 0,
    discrepancy_note TEXT,
    start_timestamp_utc TIMESTAMP,
    end_timestamp_utc TIMESTAMP,
    is_run_to_failure BOOLEAN NOT NULL DEFAULT 1,
    outcome_summary TEXT,
    UNIQUE (dataset_id, run_code)
);

CREATE TABLE IF NOT EXISTS machines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    test_run_id INTEGER REFERENCES test_runs(id) ON DELETE CASCADE,
    machine_code VARCHAR(64) NOT NULL,
    display_name VARCHAR(150) NOT NULL,
    component_type VARCHAR(80) NOT NULL DEFAULT 'rolling_element_bearing',
    bearing_model VARCHAR(120),
    position_label VARCHAR(80),
    channel_mapping_json TEXT NOT NULL,
    damage_type VARCHAR(120),
    damage_origin VARCHAR(120) NOT NULL,
    failure_documented BOOLEAN NOT NULL DEFAULT 0,
    notes TEXT,
    UNIQUE (dataset_id, machine_code)
);

CREATE TABLE IF NOT EXISTS raw_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    test_run_id INTEGER NOT NULL REFERENCES test_runs(id) ON DELETE CASCADE,
    sequence_index INTEGER NOT NULL CHECK (sequence_index >= 0),
    source_filename VARCHAR(120) NOT NULL,
    source_archive_path VARCHAR(500) NOT NULL,
    source_member_path VARCHAR(500) NOT NULL,
    measured_at TIMESTAMP,
    seconds_since_prev_snapshot DOUBLE PRECISION,
    file_size_bytes INTEGER NOT NULL,
    file_sha256 VARCHAR(64) NOT NULL,
    row_count INTEGER NOT NULL CHECK (row_count >= 0),
    channel_count INTEGER NOT NULL,
    missing_value_count INTEGER NOT NULL DEFAULT 0 CHECK (missing_value_count >= 0),
    parse_error_count INTEGER NOT NULL DEFAULT 0 CHECK (parse_error_count >= 0),
    first_raw_line TEXT,
    last_raw_line TEXT,
    ingested_at_utc TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (test_run_id, source_member_path),
    UNIQUE (test_run_id, sequence_index)
);

CREATE INDEX IF NOT EXISTS ix_raw_snapshots_run_ts ON raw_snapshots (test_run_id, measured_at);
CREATE INDEX IF NOT EXISTS ix_raw_snapshots_sha256 ON raw_snapshots (file_sha256);

CREATE TABLE IF NOT EXISTS sensor_measurements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_id INTEGER NOT NULL REFERENCES raw_snapshots(id) ON DELETE CASCADE,
    machine_id INTEGER NOT NULL REFERENCES machines(id) ON DELETE CASCADE,
    channel_number INTEGER NOT NULL CHECK (channel_number > 0),
    axis_label VARCHAR(32),
    sensor_type VARCHAR(64) NOT NULL DEFAULT 'accelerometer',
    measurement_unit VARCHAR(32),
    sequence_index INTEGER NOT NULL,
    measured_at TIMESTAMP,
    sample_count INTEGER NOT NULL CHECK (sample_count >= 0),
    null_count INTEGER NOT NULL DEFAULT 0 CHECK (null_count >= 0),
    first_raw_value DOUBLE PRECISION,
    last_raw_value DOUBLE PRECISION,
    min_value DOUBLE PRECISION,
    max_value DOUBLE PRECISION,
    mean_value DOUBLE PRECISION,
    std_value DOUBLE PRECISION,
    rms_value DOUBLE PRECISION,
    peak_abs_value DOUBLE PRECISION,
    temperature_c DOUBLE PRECISION,
    motor_current_a DOUBLE PRECISION,
    UNIQUE (snapshot_id, channel_number)
);

CREATE INDEX IF NOT EXISTS ix_sensor_meas_machine_ts ON sensor_measurements (machine_id, measured_at);
CREATE INDEX IF NOT EXISTS ix_sensor_meas_machine_seq ON sensor_measurements (machine_id, sequence_index);

CREATE TABLE IF NOT EXISTS raw_waveform_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_id INTEGER NOT NULL REFERENCES raw_snapshots(id) ON DELETE CASCADE,
    channel_number INTEGER NOT NULL,
    sample_index INTEGER NOT NULL,
    raw_value DOUBLE PRECISION,
    UNIQUE (snapshot_id, channel_number, sample_index)
);

CREATE INDEX IF NOT EXISTS ix_raw_waveform_snap_ch ON raw_waveform_samples (snapshot_id, channel_number);

CREATE TABLE IF NOT EXISTS extracted_features (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sensor_measurement_id INTEGER NOT NULL REFERENCES sensor_measurements(id) ON DELETE CASCADE,
    preprocessing_version VARCHAR(64) NOT NULL,
    kurtosis DOUBLE PRECISION,
    skewness DOUBLE PRECISION,
    crest_factor DOUBLE PRECISION,
    shape_factor DOUBLE PRECISION,
    impulse_factor DOUBLE PRECISION,
    peak_to_peak DOUBLE PRECISION,
    energy DOUBLE PRECISION,
    dominant_freq_hz DOUBLE PRECISION,
    spectral_energy DOUBLE PRECISION,
    spectral_centroid_hz DOUBLE PRECISION,
    extra_features_json TEXT,
    computed_at_utc TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (sensor_measurement_id, preprocessing_version)
);

CREATE TABLE IF NOT EXISTS model_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    version_tag VARCHAR(80) NOT NULL UNIQUE,
    algorithm VARCHAR(100) NOT NULL,
    task_type VARCHAR(64) NOT NULL,
    dataset_key VARCHAR(64) NOT NULL,
    preprocessing_version VARCHAR(64) NOT NULL,
    split_strategy TEXT NOT NULL,
    feature_names_json TEXT NOT NULL,
    hyperparameters_json TEXT,
    artifact_relative_path VARCHAR(500),
    limitations TEXT,
    is_active BOOLEAN NOT NULL DEFAULT 1,
    trained_at_utc TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS experiments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    model_version_id INTEGER NOT NULL REFERENCES model_versions(id) ON DELETE CASCADE,
    experiment_name VARCHAR(150) NOT NULL,
    test_scope TEXT NOT NULL,
    precision DOUBLE PRECISION,
    recall DOUBLE PRECISION,
    f1_score DOUBLE PRECISION,
    confusion_matrix_json TEXT,
    false_alarms_per_day DOUBLE PRECISION,
    prediction_lead_time_hours DOUBLE PRECISION,
    rul_mae_hours DOUBLE PRECISION,
    rul_rmse_hours DOUBLE PRECISION,
    notes TEXT,
    evaluated_at_utc TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    model_version_id INTEGER NOT NULL REFERENCES model_versions(id) ON DELETE CASCADE,
    machine_id INTEGER NOT NULL REFERENCES machines(id) ON DELETE CASCADE,
    snapshot_id INTEGER REFERENCES raw_snapshots(id) ON DELETE SET NULL,
    risk_level VARCHAR(32) NOT NULL
        CHECK (risk_level IN ('normal', 'low', 'moderate', 'high', 'critical', 'inconclusive')),
    risk_score DOUBLE PRECISION,
    anomaly_score DOUBLE PRECISION,
    is_anomaly BOOLEAN,
    predicted_rul_hours DOUBLE PRECISION,
    explanation_json TEXT,
    limitation_note TEXT,
    predicted_at_utc TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_predictions_machine_time ON predictions (machine_id, predicted_at_utc);

CREATE TABLE IF NOT EXISTS inspection_recommendations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prediction_id INTEGER NOT NULL REFERENCES predictions(id) ON DELETE CASCADE,
    priority_rank INTEGER NOT NULL CHECK (priority_rank >= 1),
    recommended_action TEXT NOT NULL,
    urgency_window_hours DOUBLE PRECISION,
    user_assumptions_json TEXT,
    is_user_assumption BOOLEAN NOT NULL DEFAULT 0,
    created_at_utc TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS ingestion_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    script_name VARCHAR(120) NOT NULL,
    script_version VARCHAR(40) NOT NULL,
    source_checksum_sha256 VARCHAR(64),
    snapshots_processed INTEGER NOT NULL DEFAULT 0,
    measurements_inserted INTEGER NOT NULL DEFAULT 0,
    records_skipped_existing INTEGER NOT NULL DEFAULT 0,
    parse_errors INTEGER NOT NULL DEFAULT 0,
    status VARCHAR(32) NOT NULL DEFAULT 'started'
        CHECK (status IN ('started', 'completed', 'failed')),
    details TEXT,
    started_at_utc TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    finished_at_utc TIMESTAMP
);

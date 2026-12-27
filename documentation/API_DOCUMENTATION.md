# API Documentation — Workshop Machine Failure Forecaster

Base URL (local): `http://127.0.0.1:5000`  
Content type: `application/json` (except multipart CSV upload and CSV/PDF file downloads).  
Public read/inference endpoints require **no mandatory login**. All error responses return JSON `{"error": "...", "status": <code>}` with zero stack traces or secrets.

## System & Health
| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/health`, `/api/v1/health` | Service status, SQLite connectivity check (`SELECT 1`), `data_policy`, UTC timestamp. |
| `GET` | `/api/v1/system/info` | App metadata, supported model list, upload limit, live overview counts. |

## Dashboard & Analytics
| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/analytics/overview`, `/api/v1/dashboard/overview`, `/api/v1/dashboard/metrics` | Live counts directly from SQLite (`datasets`, `test_runs`, `machines`, `raw_snapshots`, `sensor_measurements`, `extracted_features`, `model_versions`, `experiments`, `predictions`, `high_or_critical_alerts`). |
| `GET` | `/api/v1/dashboard/bearings` | Latest out-of-fold predictions per bearing with documented outcome separation. |
| `GET` | `/api/analytics/models` | All 16 LOTRO experiment records from SQLite. |
| `GET` | `/api/analytics/trends?run_code=IMS_SET_3&metric=rms` | Downsampled real time-series points (`rms`, `kurtosis`, `crest_factor`, `spectral_energy`; shutdown snapshots excluded; final active observation always retained). |

## Datasets & Measurements
| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/datasets` | Registered datasets with status, license, citation, SHA-256 checksums, limitations. |
| `GET` | `/api/datasets/<id>` | Detailed dataset record including `test_runs` metadata & discrepancy notes (`404` if missing). |
| `GET` | `/api/measurements?run_code=&search=&page=1&page_size=25` | Paginated authentic `sensor_measurements` (`temperature_c`/`motor_current_a` explicitly `null`). |
| `POST` | `/api/datasets/upload` | Non-destructive multipart CSV schema validator (`.csv` only, ≤10 MB, ≤50,000 rows). Does **not** pollute verified NASA IMS DB tables. |

## Bearings
| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/machines`, `/api/v1/bearings` | All 12 bearings with channel mappings, RMS min/avg/max, documented failure labels. |
| `GET` | `/api/v1/bearings/<bearing_id>` | Bearing details by integer `id` or `machine_code` (e.g., `IMS-S3-B3`). |
| `GET` | `/api/machines/<id>/measurements`, `/api/v1/bearings/<id>/history` | Paginated raw channel measurements (`?page=&page_size=&channel=`). |
| `GET` | `/api/machines/<id>/features`, `/api/v1/bearings/<id>/features` | Paginated Stage 4 calculated features (`data_category: "CALCULATED"`). |

## Models, Experiments, Predictions & Provenance
| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/v1/models`, `/api/v1/models/<id>` | Model registry (`4` approved Stage 5 models) + nested experiments. |
| `GET` | `/api/v1/experiments`, `/api/v1/experiments/<id>` | All `16` LOTRO evaluation records (`4` overall + `12` per-fold). |
| `GET` | `/api/predictions`, `/api/v1/predictions`, `/api/v1/predictions/<id>` | Stored `12` latest out-of-fold predictions with provenance & explanation JSON. |
| `GET` | `/api/v1/bearings/<id>/predictions` | Predictions for a specific bearing. |
| `POST` | `/api/predictions/run` | Body: `{"machine_id": "IMS-S3-B3", "model_version": "random_forest_cls_v1"}`. Runs saved Joblib model read-only on latest active snapshot. |
| `POST` | `/api/v1/forecast/anomaly` | Body: `{"features": {21 features}}`. Returns anomaly score (`NOT a failure probability`). |
| `POST` | `/api/v1/forecast/classification` | Body: `{"features": {21 features}}`. Returns failure risk score, level, class. |
| `POST` | `/api/v1/forecast/rul` | Body: `{"features": {21 features}}`. Returns indicative RUL hours + extrapolation warning. |
| `GET` | `/api/v1/provenance/summary` | Policy, datasets, ingestion logs, unlinked prediction count (`0`). |
| `GET` | `/api/v1/provenance/predictions/<id>` | Full chain linking prediction to `snapshot_id`, `source_member_path`, `source_file_sha256`. |

## Inspection Planner & Reports
| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/inspections/plan` | Body: `{"technician_count": 1, "inspection_duration_minutes": 45, "shift_hours": 8}`. Marks all schedule outputs `is_user_assumption: true`. |
| `GET` | `/api/reports/export?format=pdf|csv&scope=overview|models|provenance&model_version=...` | Streams downloadable CSV or ReportLab PDF containing provenance, SHA-256, UTC timestamp, metrics, and limitations. |

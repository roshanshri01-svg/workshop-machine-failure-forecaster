# Relational Database Schema & Raw Preservation Strategy (Stage 3)

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    datasets ||--o{ test_runs : contains
    datasets ||--o{ machines : registers
    datasets ||--o{ ingestion_logs : audits
    test_runs ||--o{ machines : groups
    test_runs ||--o{ raw_snapshots : captures
    raw_snapshots ||--o{ sensor_measurements : summarizes_per_channel
    raw_snapshots ||--o{ raw_waveform_samples : optional_drilldown
    machines ||--o{ sensor_measurements : records
    sensor_measurements ||--o{ extracted_features : derives
    model_versions ||--o{ experiments : evaluates
    model_versions ||--o{ predictions : produces
    machines ||--o{ predictions : forecasts
    raw_snapshots ||--o{ predictions : references
    predictions ||--o{ inspection_recommendations : prioritizes
```

## 2. Tables Overview (12 Normalized Tables)

| Table | Purpose | Planned Row Count (NASA IMS) |
| --- | --- | ---: |
| `datasets` | Dataset metadata, source URLs, licenses, checksums, environment/damage types, limitations, authenticity `CHECK` flags | 3 *(1 active: `nasa_ims`; 2 metadata-only: `femto_pronostia`, `paderborn_kat`)* |
| `test_runs` | Experiment/endurance sessions (`IMS_SET_1`, `IMS_SET_2`, `IMS_SET_3`), operating RPM/load, archival discrepancy notes | 3 |
| `machines` | Bearing identifiers (`IMS-S1-B1`..`IMS-S3-B4`), bearing model (`Rexnord ZA-2115`), channel mappings, documented failure mode | 12 *(4 documented failed, 8 no documented failure)* |
| `raw_snapshots` | Catalog of **every single original snapshot file** — exact timestamp, sequence, byte size, SHA-256 hash, missing/error counts, verbatim first/last raw ASCII lines | **9,464** *(2,156 + 984 + 6,324)* |
| `sensor_measurements` | Per-snapshot, per-channel deterministic summary of unmodified raw readings + exact first/last raw value + `NULL`-capable non-vibration columns | **46,480** *(2,156×8 + 984×4 + 6,324×4)* |
| `raw_waveform_samples` | Optional sample-level raw storage for CSV uploads or targeted drill-down inspection | 0 initially *(avoids ~20 GB bloat)* |
| `extracted_features` | Stage 4 calculated statistical/spectral features tagged with `preprocessing_version` | 0 *(populated in Stage 4)* |
| `model_versions` | Stage 5 ML model registry, hyperparameters, split policy, artifact path, limitations | 0 *(populated in Stage 5)* |
| `experiments` | Stage 5 evaluation results (precision, recall, F1, confusion matrix, false alarms/day, lead time, MAE/RMSE) | 0 *(populated in Stage 5)* |
| `predictions` | Stage 5/7 inference outputs clearly separated from measured values | 0 *(populated in Stage 5/7)* |
| `inspection_recommendations` | Stage 6/7 prioritized inspections flagging `is_user_assumption` | 0 *(populated in Stage 6/7)* |
| `ingestion_logs` | Immutable audit trail of every ingestion execution (script version, checksums, inserted/skipped/error counts) | 1 per ingestion run |

## 3. How Original Records Are Preserved (100% Lossless Traceability)

Why we **do not** stuff 193,822,720 raw waveform rows (~980M floating-point values, ~15–25 GB) directly into SQLite / Render free PostgreSQL:
- It would exceed cloud free-tier storage limits and severely degrade public web query speed.

How we preserve **100% authentic, unmodified, lossless traceability** instead:
1. **Immutable Source Archives**: The official NASA `IMS.zip` (`SHA-256: 6cb42c26...`) and nested `1st_test.rar`, `2nd_test.rar`, `3rd_test.rar` remain completely untouched in `datasets/raw/nasa_ims/`.
2. **Temporary Read-Only Extraction**: `ingest_nasa_ims.py` extracts each `.rar` to an OS temporary folder, reads ASCII files read-only, and cleans up the temp folder — raw files are never modified.
3. **File-Level Provenance (`raw_snapshots`)**: Every single one of the **9,464 original snapshot files** gets its own row storing:
   - exact `source_archive_path` and `source_member_path` (including `4th_test/txt/...` for Set 3!)
   - exact `file_sha256` and `file_size_bytes`
   - exact `measured_at` timestamp from filename and `seconds_since_prev_snapshot` (preserving real overnight/weekend gaps)
   - verbatim unmodified `first_raw_line` and `last_raw_line` ASCII strings
   - exact `row_count`, `missing_value_count`, and `parse_error_count`
4. **Channel-Level Measured Summaries (`sensor_measurements`)**: Every channel of every snapshot (**46,480 rows**) stores:
   - `sample_count` and `null_count` (missing/NaN/non-numeric tokens preserved as `NULL` counts, never invented)
   - exact `first_raw_value` and `last_raw_value`
   - deterministic unmodified bounds/moments (`min`, `max`, `mean`, `std`, `rms`, `peak_abs`) computed directly using Welford's algorithm from raw readings in `g`
   - `temperature_c` and `motor_current_a` explicitly stored as `NULL` (since NASA IMS ASCII files lack those sensors)
5. **On-Demand Raw Drill-Down (`raw_waveform_samples`)**: Dedicated schema table ready for smaller CSV uploads or targeted single-snapshot waveform inspection.

## 4. Database-Level Integrity & Anti-Synthetic Enforcement
- **Foreign keys enforced** on every SQLite connection (`PRAGMA foreign_keys=ON;`) and natively in PostgreSQL.
- **Anti-synthetic `CHECK` constraints** on `datasets`:
  - `is_synthetic = 0`
  - `data_origin IN ('authentic_public_dataset', 'validated_user_upload')`
- **Deduplication / Idempotency**: Unique constraints on `(dataset_id, run_code)`, `(dataset_id, machine_code)`, `(test_run_id, source_member_path)`, `(test_run_id, sequence_index)`, and `(snapshot_id, channel_number)`.
- **Performance Indexes**: Composite indexes on `(test_run_id, measured_at)`, `(machine_id, measured_at)`, `(machine_id, sequence_index)`, `(machine_id, predicted_at_utc)`, and `raw_snapshots.file_sha256`.

## 5. Multi-Dataset Extensibility (PRONOSTIA & Paderborn Ready)
- `datasets.status` cleanly tracks:
  - `nasa_ims`: `active` (ready for ingestion upon schema approval)
  - `femto_pronostia`: `hold_security_review` (metadata registered only; **no** GitHub mirror fetched yet; **0** sensor rows)
  - `paderborn_kat`: `registered_pending_upstream` (metadata registered only; official server HTTP 503; **0** sensor rows)
- `sensor_measurements` already supports heterogeneous sampling rates (via `test_runs.sampling_rate_hz`), `temperature_c`, `motor_current_a`, and multi-axis labels — without forcing incompatible datasets to merge.

## 6. Files Created
- ORM Models: [models.py](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/backend/app/models.py)
- DB Engine & Session: [db.py](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/backend/app/db.py)
- SQL DDL Migration: [001_initial_schema.sql](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/database/migrations/001_initial_schema.sql)
- Schema Initializer: [init_db.py](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/database/scripts/init_db.py)
- NASA IMS Ingestion Script: [ingest_nasa_ims.py](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/database/scripts/ingest_nasa_ims.py)

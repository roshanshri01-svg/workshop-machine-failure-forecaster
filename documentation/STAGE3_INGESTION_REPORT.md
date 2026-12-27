# Stage 3 Verification Report — Authentic NASA IMS Ingestion

## 1. Execution Summary
- **Status**: **COMPLETED — ALL 8/8 POST-INGESTION INTEGRITY CHECKS PASSED**
- **Script Executed**: [ingest_nasa_ims.py](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/database/scripts/ingest_nasa_ims.py) (v1.0.0)
- **Pre-Ingestion Backup**: `database/backups/workshop_forecaster_pre_ingest_20261227_172948.db` (`204,800` bytes)
- **Production Database**: `database/workshop_forecaster.db` (`16,740,352` bytes / **15.96 MiB**)
- **Elapsed Time**: `2,904.14s` (`ingestion_logs.id = 1`)
- **Synthetic Data Inserted**: **0** (`is_synthetic = 0`, `data_origin = 'authentic_public_dataset'`)
- **Original Raw Archive SHA-256 (`IMS.zip`)**:
  - Expected (Stage 2 manifest): `6cb42c263b0281c725abf99f4b9fcf49915c949f31dbd2333877dc2e06ce9ec2`
  - Actual (post-ingestion): `6cb42c263b0281c725abf99f4b9fcf49915c949f31dbd2333877dc2e06ce9ec2` (**UNCHANGED**)

---

## 2. Verified Table Row Counts

| Table | Expected | Actual | Status |
| --- | ---: | ---: | --- |
| `datasets` | 3 | **3** | PASS (`nasa_ims` active; `femto_pronostia` hold; `paderborn_kat` pending) |
| `test_runs` | 3 | **3** | PASS |
| `machines` | 12 | **12** | PASS (4 documented failed, 8 no failure documented) |
| `raw_snapshots` | 9,464 | **9,464** | PASS |
| `sensor_measurements` | 46,480 | **46,480** | PASS |
| `raw_waveform_samples` | 0 | **0** | PASS (raw waveforms retained in immutable official archives) |
| `extracted_features` | 0 | **0** | PASS (Stage 4) |
| `model_versions` | 0 | **0** | PASS (Stage 5) |
| `experiments` | 0 | **0** | PASS (Stage 5) |
| `predictions` | 0 | **0** | PASS (Stage 5/7) |
| `inspection_recommendations` | 0 | **0** | PASS (Stage 6/7) |
| `ingestion_logs` | ≥ 1 completed | **1 completed** | PASS |

---

## 3. Per-Run Reconciliation & Timestamp Spans

| Test Run | Documented Files (PDF) | Actual Snapshots Ingested | Channels | Channel Records | Sequence Range | Rows / File | First Timestamp | Last Timestamp |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| `IMS_SET_1` | 2,156 | **2,156** | 8 | **17,248** | `0..2155` | `20480` | `2003-10-22 12:06:24` | `2003-11-25 23:39:56` |
| `IMS_SET_2` | 984 | **984** | 4 | **3,936** | `0..983` | `20480` | `2004-02-12 10:32:39` | `2004-02-19 06:22:39` |
| `IMS_SET_3` | 4,448 *(discrepancy noted)* | **6,324** | 4 | **25,296** | `0..6323` | `20480` | `2004-03-04 09:27:46` | `2004-04-18 02:42:55` |

---

## 4. Authentic Bearing RMS Summary (`sensor_measurements`, unit: `g`)

| Bearing Code | Documented Failure | Damage Type | Channel Records | Min RMS (g) | Avg RMS (g) | Max RMS (g) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| `IMS-S1-B1` | No | `NULL` | 4,312 | 0.1168 | 0.1491 | 0.1750 |
| `IMS-S1-B2` | No | `NULL` | 4,312 | 0.1202 | 0.1446 | 0.2119 |
| `IMS-S1-B3` | **Yes** | `inner_race_defect` | 4,312 | 0.1289 | 0.1632 | **0.5936** |
| `IMS-S1-B4` | **Yes** | `roller_element_defect` | 4,312 | 0.0622 | 0.1477 | 0.2373 |
| `IMS-S2-B1` | **Yes** | `outer_race_failure` | 984 | 0.0015 | 0.1061 | **0.7250** |
| `IMS-S2-B2` | No | `NULL` | 984 | 0.0012 | 0.0988 | 0.2183 |
| `IMS-S2-B3` | No | `NULL` | 984 | 0.0012 | 0.1047 | 0.1874 |
| `IMS-S2-B4` | No | `NULL` | 984 | 0.0021 | 0.0603 | 0.1484 |
| `IMS-S3-B1` | No | `NULL` | 6,324 | 0.0019 | 0.0742 | 0.1551 |
| `IMS-S3-B2` | No | `NULL` | 6,324 | 0.0028 | 0.0810 | 0.2729 |
| `IMS-S3-B3` | **Yes** | `outer_race_failure` | 6,324 | 0.0040 | 0.0724 | **0.7588** |
| `IMS-S3-B4` | No | `NULL` | 6,324 | 0.0019 | 0.0557 | 0.3120 |

Notice the real-world physical degradation signatures already visible in the unmodified measurements:
- `IMS-S1-B3` (inner race defect) reaches **0.5936 g** max RMS.
- `IMS-S2-B1` (outer race failure) reaches **0.7250 g** max RMS.
- `IMS-S3-B3` (outer race failure) reaches **0.7588 g** max RMS.
- `IMS-S1-B4` (roller element defect) exhibits a subtler RMS rise (`0.2373 g`), highlighting why higher-order statistical/frequency features (Stage 4) matter.
- Minimum RMS values near `0.001–0.004 g` in Sets 2 & 3 warrant explicit inspection during Stage 4 EDA (e.g., idle/shutdown or restart snapshots!).

---

## 5. Quality, Missing-Value & Integrity Audit
- **SQLite `PRAGMA integrity_check;`**: `ok`
- **SQLite `PRAGMA foreign_key_check;`**: `0` violations
- **Total missing accelerometer values**: `0`
- **Total parsing errors**: `0`
- **Total skipped duplicate records**: `0`
- **Structurally unavailable fields**: `temperature_c` = `NULL` across all 46,480 rows; `motor_current_a` = `NULL` across all 46,480 rows
- **Pending/held datasets isolation**:
  - `femto_pronostia` (`hold_security_review`): **0** test runs, **0** machines, **0** measurements
  - `paderborn_kat` (`registered_pending_upstream`): **0** test runs, **0** machines, **0** measurements

---

## 6. Automated Post-Ingestion Test Results
Command: `python -m pytest tests/test_stage3_post_ingestion.py -v`

- `test_sqlite_integrity_and_foreign_keys` — **PASSED**
- `test_exact_table_row_counts` — **PASSED**
- `test_per_run_snapshot_and_channel_counts` — **PASSED**
- `test_zero_synthetic_and_no_pending_dataset_leakage` — **PASSED**
- `test_missing_parse_audit_and_structural_nulls` — **PASSED**
- `test_documented_bearing_failures_match_official_pdf` — **PASSED**
- `test_raw_snapshot_traceability_byte_for_byte_sample` — **PASSED**
- `test_original_ims_zip_sha256_unchanged` — **PASSED**
- **Result: 8 passed in 4.21s**

---

## 7. Next Step
Awaiting user review and approval before starting **Stage 4: Data cleaning, preprocessing and exploratory analysis**.

# Stage 4 Preprocessing & Data Cleaning Report

## 1. Environment & Dependency Setup (Phase 1)
Installed strictly required scientific libraries into Python 3.12.10 without modifying unrelated dependencies:
- `numpy`: `2.5.5`
- `pandas`: `2.3.3`
- `scipy`: `1.18.1`
- `matplotlib`: `3.11.2`
- Pre-existing unchanged: `Flask 3.0.0`, `SQLAlchemy 2.1.5`, `pytest 9.1.1`

## 2. Raw Data & Database Validation (Phase 2)
Source artifact: [stage4_raw_validation_v1.json](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/datasets/processed/stage4_raw_validation_v1.json)
- **Pre-Stage-4 backup**: `database/backups/workshop_forecaster_pre_stage4_20261227_183117.db`
- **Original `IMS.zip` SHA-256 (unchanged)**: `6cb42c263b0281c725abf99f4b9fcf49915c949f31dbd2333877dc2e06ce9ec2`
- **SQLite `PRAGMA integrity_check`**: `ok` (`0` foreign key violations)
- **Verified raw table counts**: `datasets = 3`, `test_runs = 3`, `machines = 12`, `raw_snapshots = 9,464`, `sensor_measurements = 46,480`
- **Missing / error audit**: `0` missing accelerometer values, `0` parse errors, `0` NULL summary rows, `0` duplicate channel rows, `0` zero-variance/zero-RMS rows
- **Structurally unavailable fields**: `non_null_temperature_c = 0`, `non_null_motor_current_a = 0` (preserved as `NULL`, never invented)

## 3. Non-Destructive Cleaning Operations (Phase 3)
Source artifact: [stage4_cleaning_audit_v1.json](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/datasets/processed/stage4_cleaning_audit_v1.json)
- **Zero raw rows modified or deleted.** Zero missing values imputed or fabricated.
- **Zero raw files altered**: `0` SHA-256 mismatches across all 9,464 snapshot files read during extraction.
- **Quality flag counts across all 46,480 derived rows**:
  - `ok`: **`46,260`**
  - `post_gap_restart` (`seconds_since_prev_snapshot > 1800 s` / 30 min pause): **`208`**
  - `post_failure_noise_floor` (all channels in snapshot `< 0.01 g` RMS — stopped shaft): **`12`** rows across **`3`** snapshots (`IMS_SET_2` seq `982–983`, `IMS_SET_3` seq `6323`)
- **Constant signal rows**: `0`
- **Non-finite samples dropped during calculation**: `0`
- **Duplicate derived keys (`sensor_measurement_id`, `preprocessing_version`)**: `0`

## 4. Waveform Signal-Processing Policy (Phase 4)
- **Sampling rate**: `fs = 20,000 Hz`; snapshot length `N = 20,480` samples (`1.024 s`, frequency resolution `df = 0.9765625 Hz`, Nyquist `10,000 Hz`).
- **Filtering policy**: **No bandpass or smoothing filter** applied to raw waveforms, preserving real high-frequency bearing defect impulses.
- **AC-coupling for FFT only**: Waveform mean is subtracted strictly inside the `np.fft.rfft(x - np.mean(x))` call so DC bias never masks the dominant AC vibration frequency.
- **Edge-case safety**: Constant signals / zero denominators safely return `NULL`/`None` (never `NaN`/`Inf` or exceptions).
- **Execution modules**: [feature_extraction.py](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/backend/app/ml/feature_extraction.py) and [run_stage4_pipeline.py](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/database/scripts/run_stage4_pipeline.py).

## 5. Timestamp & Runtime Accounting
Source artifact: [nasa_ims_eda_summary_v1.json](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/datasets/processed/nasa_ims_eda_summary_v1.json)
- `IMS_SET_1`: `827.56 h` wall-clock vs. **`341.27 h`** active runtime (`24` gap restarts, `0` shutdown snapshots)
- `IMS_SET_2`: `163.83 h` wall-clock vs. **`163.50 h`** active runtime (`0` gap restarts, `2` shutdown snapshots)
- `IMS_SET_3`: `1,073.25 h` wall-clock vs. **`1,052.55 h`** active runtime (`4` gap restarts, `1` shutdown snapshot)

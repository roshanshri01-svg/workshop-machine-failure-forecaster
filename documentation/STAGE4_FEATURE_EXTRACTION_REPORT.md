# Stage 4 Feature Extraction Report (`ims_v1.0`)

## 1. Execution Totals & Traceability
- **Preprocessing Version**: `ims_v1.0`
- **Original Snapshots Processed**: **`9,464`**
- **Channel Records / Waveforms Analyzed**: **`46,480`** (100% of verified NASA IMS waveforms, `951,910,400` real readings)
- **Feature Records Written to `extracted_features`**: **`46,480`** (`0` skipped, `0` duplicates)
- **Processed CSV Export**: [nasa_ims_features_v1.csv](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/datasets/processed/nasa_ims_features_v1.csv) (`37,971,538` bytes, `46,480` rows, `59` columns)
- **Elapsed Pipeline Runtime**: `1,472.04 s` (NumPy/SciPy vectorized FFT + batch SQLAlchemy insert)
- **Float64 Agreement vs. Stage 3 Welford DB**:
  - `max_rms_diff_vs_stage3_db = 5.329070518200751e-15`
  - `max_mean_diff_vs_stage3_db = 1.4988010832439613e-15`
- **Raw Archive Traceability**: Every row retains `sensor_measurement_id`, `snapshot_id`, `machine_id`, `machine_code`, `test_run_id`, `run_code`, `sequence_index`, `source_filename`, `source_member_path`, `measured_at`, `channel_number`, and `axis_label`.

## 2. Extracted Features & Formulas

### A. Time-Domain Features (Direct From Raw 20,480-Sample Waveform)
| Feature | Formula / Convention | Units | Stored Location |
| --- | --- | --- | --- |
| `mean` | `mean(x)` | `g` | `extra_features_json` + CSV |
| `std` | population std (`ddof=0`) | `g` | `extra_features_json` + CSV |
| `variance` | `std²` | `g²` | `extra_features_json` + CSV |
| `rms` | `sqrt(mean(x²))` | `g` | `extra_features_json` + CSV |
| `min`, `max` | `min(x)`, `max(x)` | `g` | `extra_features_json` + CSV |
| `peak_to_peak` | `max(x) - min(x)` | `g` | `extracted_features.peak_to_peak` + CSV |
| `peak_abs` | `max(|x|)` | `g` | `extra_features_json` + CSV |
| `energy` | `mean(x²)` | `g²` | `extracted_features.energy` + CSV |
| `skewness` | `scipy.stats.skew(x, bias=True)` | dimensionless | `extracted_features.skewness` + CSV |
| `kurtosis` | **Pearson** `scipy.stats.kurtosis(x, fisher=False, bias=True)` (Gaussian = `3.0`) | dimensionless | `extracted_features.kurtosis` + CSV |
| `crest_factor` | `peak_abs / rms` | dimensionless | `extracted_features.crest_factor` + CSV |
| `impulse_factor` | `peak_abs / mean(|x|)` | dimensionless | `extracted_features.impulse_factor` + CSV |
| `shape_factor` | `rms / mean(|x|)` | dimensionless | `extracted_features.shape_factor` + CSV |

### B. Frequency-Domain Features (AC-Coupled `rfft`, `fs = 20,000 Hz`, `df = 0.9765625 Hz`, Nyquist = `10,000 Hz`)
| Feature | Formula / Convention | Units | Stored Location |
| --- | --- | --- | --- |
| `dominant_freq_hz` | Frequency of max AC magnitude bin (`k ≥ 1`) | `Hz` | `extracted_features.dominant_freq_hz` + CSV |
| `spectral_energy` | Single-sided AC power sum (`2|X_k|²/N²`, Nyquist un-doubled) | `g²` | `extracted_features.spectral_energy` + CSV |
| `spectral_centroid_hz` | `sum(f_k · |X_k|) / sum(|X_k|)` (`k ≥ 1`) | `Hz` | `extracted_features.spectral_centroid_hz` + CSV |
| `band_energy_0_500_hz` | AC power in `(0, 500] Hz` | `g²` | `extra_features_json` + CSV |
| `band_energy_500_2000_hz` | AC power in `(500, 2000] Hz` | `g²` | `extra_features_json` + CSV |
| `band_energy_2000_5000_hz` | AC power in `(2000, 5000] Hz` | `g²` | `extra_features_json` + CSV |
| `band_energy_5000_10000_hz` | AC power in `(5000, 10000] Hz` | `g²` | `extra_features_json` + CSV |

### C. Strictly Causal (Leakage-Free) Temporal & Quality Features
All rolling/baseline features at snapshot `t` use **strictly observations `≤ t`** within the same `(machine_id, channel_number)`, skipping flagged shutdown snapshots so power-off noise never distorts rolling statistics:
- `wall_clock_hours_elapsed`, `active_runtime_hours`
- `rms_roll_mean_6`, `rms_roll_std_6`, `rms_roll_max_6`, `rms_roll_mean_36`
- `rms_delta_1`, `rms_rate_per_hour` (`NULL` across gap restarts >30 min)
- `baseline_mean_rms`, `baseline_std_rms` (expanding causal mean/std during `[0..49]`, frozen at first 50 active snapshots thereafter)
- `rms_ratio_to_baseline`, `baseline_zscore`, `is_candidate_anomaly` (`baseline_zscore > 3.0`, exploratory only — NOT an ML prediction)
- `is_likely_shutdown` (same-timestamp `t` sibling max RMS `< 0.01 g`), `is_gap_restart`, `is_constant_signal`, `quality_flag`

## 3. Independent Validation
1. **Analytic sine-wave fixture** (isolated in memory, `1000 Hz`, amp `2.0 g`, DC `+0.5 g`): exact `dominant_freq_hz = 1000.0 Hz`, `mean = 0.5`, `std ≈ √2`, `spectral_energy ≈ 2.0`, `kurtosis ≈ 1.5` (PASS).
2. **Real NASA IMS raw archive re-read** (`IMS_SET_2`, `seq 500`, `ch 1`): independent re-computation matched SQLite `extracted_features` to `rel=1e-9` across kurtosis, skewness, crest factor, dominant frequency, spectral energy, peak-to-peak, and energy (PASS).
3. **Live audit chain spot-check** (`IMS_SET_3`, `seq 6000`, `ch 3`, `sensor_measurement_id = 45187`): raw archive SHA-256 `731ea9108edffbac4d36ca31a3c6351bd1b9fd1b945694c7a3b6934f3caf7a39`, DB & CSV both record `kurtosis = 3.1392878211358286`, `dominant_freq_hz = 986.328125`, `quality_flag = ok` (PASS).
4. **Counterfactual leakage perturbation test**: mutating future rows `60..79` to `99.9 g` produced identical features on all earlier rows `0..59` (`rtol=1e-12`, `atol=1e-12`) (PASS).

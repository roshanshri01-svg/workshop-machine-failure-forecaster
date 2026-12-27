# Stage 4 Exploratory Data Analysis & Bearing Degradation Report

Source summary: [nasa_ims_eda_summary_v1.json](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/datasets/processed/nasa_ims_eda_summary_v1.json)
Charts directory: `reports/stage4_eda/` (10 PNG charts generated strictly from real NASA IMS data; `46,468` active rows, `12` shutdown rows flagged & preserved).

## 1. Cross-Session Comparison

| Session | Snapshots | Channels | Wall-Clock (h) | Active Runtime (h) | Median RMS (g) | Max RMS (g) | Shutdown Snaps | Gap Restarts | Univariate Flag % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `IMS_SET_1` | 2,156 | 8 | 827.56 | 341.27 | 0.1497 | 0.5936 | 0 | 24 | 83.57% |
| `IMS_SET_2` | 984 | 4 | 163.83 | 163.50 | 0.0941 | 0.7250 | 2 | 0 | 26.22% |
| `IMS_SET_3` | 6,324 | 4 | 1,073.25 | 1,052.55 | 0.0708 | 0.7588 | 1 | 4 | 4.03% |

> **EDA Observation**: A naive univariate baseline threshold (`baseline_zscore > 3.0` vs. first 50 active snapshots) flags **83.57%** of Set 1 rows — **including non-failed sibling bearings `IMS-S1-B1` (95.64%) and `IMS-S1-B2` (92.76%)** — because of run-in drift and test-rig restarts. This shows why simple static thresholding is inadequate as a standalone detector.

## 2. Per-Bearing Early (First 10%) vs. Final (Last 10%) Comparison

| Bearing | Documented Failure | Damage Type | Early RMS (g) | Late RMS (g) | RMS Growth | Max RMS (g) | Early Kurtosis | Late Kurtosis | Max Kurtosis | Late Crest |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `IMS-S1-B1` | No | — | 0.1321 | 0.1538 | 1.164× | 0.1750 | 4.13 | 3.90 | 6.07 | 4.50 |
| `IMS-S1-B2` | No | — | 0.1320 | 0.1522 | 1.153× | 0.2119 | 3.24 | 3.32 | 3.91 | 4.12 |
| **`IMS-S1-B3`** | **Yes** | `inner_race_defect` | 0.1403 | 0.1948 | **1.389×** | **0.5936** | 3.49 | **8.85** | **74.56** | **9.31** |
| **`IMS-S1-B4`** | **Yes** | `roller_element_defect` | 0.1202 | 0.1785 | **1.485×** | 0.2373 | 4.16 | 4.29 | **74.55** | 4.93 |
| **`IMS-S2-B1`** | **Yes** | `outer_race_failure` | 0.0777 | 0.2210 | **2.843×** | **0.7250** | 3.46 | **4.70** | **17.11** | 5.15 |
| `IMS-S2-B2` | No | — | 0.0953 | 0.1339 | 1.406× | 0.2183 | 3.21 | 3.04 | 5.45 | 4.34 |
| `IMS-S2-B3` | No | — | 0.1051 | 0.1378 | 1.311× | 0.1874 | 4.58 | 3.20 | 6.70 | 5.58 |
| `IMS-S2-B4` | No | — | 0.0556 | 0.0885 | 1.591× | 0.1484 | 3.15 | 3.20 | 3.97 | 4.35 |
| `IMS-S3-B1` | No | — | 0.0748 | 0.0841 | 1.123× | 0.1551 | 3.54 | 3.48 | 5.06 | 5.57 |
| `IMS-S3-B2` | No | — | 0.0860 | 0.0948 | 1.103× | 0.2729 | 3.31 | 3.13 | 3.94 | 5.04 |
| **`IMS-S3-B3`** | **Yes** | `outer_race_failure` | 0.0665 | 0.1154 | **1.736×** | **0.7588** | 3.18 | 3.41 | **19.74** | 4.81 |
| `IMS-S3-B4` | No | — | 0.0516 | 0.0740 | 1.436× | 0.3120 | 3.24 | 3.17 | 3.88 | 4.60 |

## 3. Observed Indicators vs. Inferred Degradation
- **Measured fact — Amplitude escalation**: Both outer-race failures (`IMS-S2-B1`, `IMS-S3-B3`) and the inner-race failure (`IMS-S1-B3`) exhibit sharp late-stage RMS spikes (`0.59–0.76 g`).
- **Measured fact — Impulsiveness reveals subtle roller defect**: Although `IMS-S1-B4` (`roller_element_defect`) reaches only `0.2373 g` max RMS (close to non-failed `IMS-S1-B2`'s `0.2119 g`), its **Pearson kurtosis spikes to `74.55`** (vs. non-failed siblings `3.91–6.07`). Every documented failed bearing reached max kurtosis **`≥ 17.11`**, while **no** non-failed bearing exceeded **`6.70`**.
- **Top Correlations with RMS** (active rows, `n = 46,468`): `std (+0.8273)`, `peak_abs (+0.7800)`, `peak_to_peak (+0.7351)`, `band_energy_5000_10000_hz (+0.6251)`, `spectral_energy (+0.6235)`, `shape_factor (-0.6022)`, `spectral_centroid_hz (+0.5731)`, `band_energy_2000_5000_hz (+0.5599)`.
- **Scope distinction**: Exploratory analysis documents observed statistical patterns — it does **not** establish a validated failure predictor or Remaining Useful Life estimate.

## 4. Generated Visualizations
1. [01_rms_distribution.png](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/reports/stage4_eda/01_rms_distribution.png) (`59,424 B`)
2. [02_rms_trends_all_sets.png](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/reports/stage4_eda/02_rms_trends_all_sets.png) (`249,402 B`)
3. [03_kurtosis_trends.png](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/reports/stage4_eda/03_kurtosis_trends.png) (`278,891 B`)
4. [04_skewness_distribution.png](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/reports/stage4_eda/04_skewness_distribution.png) (`49,342 B`)
5. [05_crest_factor_by_bearing.png](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/reports/stage4_eda/05_crest_factor_by_bearing.png) (`71,305 B`)
6. [06_frequency_band_energy.png](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/reports/stage4_eda/06_frequency_band_energy.png) (`136,798 B`)
7. [07_degradation_normalized_life.png](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/reports/stage4_eda/07_degradation_normalized_life.png) (`103,901 B`)
8. [08_session_comparison.png](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/reports/stage4_eda/08_session_comparison.png) (`68,560 B`)
9. [09_anomaly_distribution.png](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/reports/stage4_eda/09_anomaly_distribution.png) (`65,840 B`)
10. [10_feature_correlation_heatmap.png](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/reports/stage4_eda/10_feature_correlation_heatmap.png) (`265,202 B`)

## 5. Known Limitations
- Only **3 run-to-failure sessions** (4 documented failed bearings out of 12 positions) from a **constant-speed, constant-load laboratory rig** (2,000 RPM, 6,000 lbs radial load).
- Vibration-only measurements (`temperature_c` and `motor_current_a` unavailable / `NULL`).
- Channel asymmetry (`Set 1`: 2 axes/bearing; `Sets 2–3`: 1 axis/bearing).
- Static 50-snapshot univariate z-score produces elevated false positives on non-failing bearings due to drift/run-in.
- Cross-bearing mechanical coupling on the same shaft means a severe defect in one bearing can transmit elevated RMS to neighboring housings (observable in `IMS-S2-B2`/`B3`/`B4` late RMS growth).

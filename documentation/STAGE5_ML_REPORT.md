# Stage 5 Machine Learning Development & Evaluation Report

## 1. Execution & Consistency Summary
- **Pipeline Script**: [train_models.py](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/backend/app/ml/train_models.py) (patched with `"channel_number"` included in `fold_out` prior to this clean run)
- **Pre-Stage-5 Backup**: `database/backups/workshop_forecaster_pre_stage5_20261227_193255.db` (`82,771,968` bytes)
- **Input Dataset**: [nasa_ims_features_v1.csv](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/datasets/processed/nasa_ims_features_v1.csv) (`46,468` active channel-snapshot rows; `12` flagged shutdown rows excluded from training/evaluation, never deleted from DB)
- **Feature Matrix**: `21` authentic causal/time/spectral features (`0` forbidden target, runtime, or future-derived columns)
- **Validation Strategy**: **Leave-One-Test-Run-Out (LOTRO) 3-fold CV** across `IMS_SET_1`, `IMS_SET_2`, and `IMS_SET_3` (strictly session-disjoint: `assert set(train_df["run_code"]).isdisjoint(set(test_df["run_code"]))`).
- **Artifacts Generated (same source version)**:
  - `models/baseline_rule_v1.joblib`, `models/isolation_forest_v1.joblib`, `models/random_forest_cls_v1.joblib`, `models/random_forest_rul_v1.joblib`
  - `models/healthy_reference_stats_v1.json`, `models/model_registry_v1.json`
  - `datasets/processed/nasa_ims_oof_predictions_v1.csv` (`46,468` rows, `42` columns, **`channel_number` present = `True`**)
  - `reports/stage5_ml/{01..04}_*.png`
- **Database Records Persisted** (`integrity_check=ok`, `0` FK violations):
  - `model_versions`: **`4`** | `experiments`: **`16`** | `predictions`: **`12`** (strictly out-of-fold latest active snapshot per bearing)
- **Unchanged Raw & Stage 4 Data**: `raw_snapshots = 9,464`, `sensor_measurements = 46,480`, `extracted_features = 46,480`, `IMS.zip` SHA-256 unchanged (`6cb42c263b0281c725abf99f4b9fcf49915c949f31dbd2333877dc2e06ce9ec2`).

---

## 2. Proxy Label Definition (Transparent Operational Assumption)
NASA IMS documents **which bearing failed at the end of each endurance test**, not an exact timestamp for incipient damage onset. Therefore:
- **`target_degraded = 1`** for the **final 15% of active runtime hours** on documented failed bearings (`IMS-S1-B3`, `IMS-S1-B4`, `IMS-S2-B1`, `IMS-S3-B3`); `0` otherwise.
- **`true_rul_hours`** = remaining active runtime hours until the final active snapshot (defined **only** on documented failed bearings; `NULL` on non-failed bearings).
- Neither `life_fraction`, `active_runtime_hours`, nor `true_rul_hours` is used as a model input feature.

---

## 3. Pooled Out-of-Fold (LOTRO) Model Comparison

| Model | Task | Precision | Recall | F1-Score | Confusion Matrix `[[TN,FP],[FN,TP]]` | False Alarms / Day | Mean Lead Time (h) | RUL MAE (h) | RUL RMSE (h) |
| --- | --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| `baseline_rule_v1` | Failure risk | 0.0918 | 0.6722 | 0.1615 | `[[28330, 15768], [777, 1593]]` | 25.94 | 188.43 | — | — |
| `isolation_forest_v1` | Anomaly det. | 0.0595 | **0.7671** | 0.1104 | `[[15359, 28739], [552, 1818]]` | 70.34 | 474.52 | — | — |
| **`random_forest_cls_v1`** | Failure risk | **0.6284** | 0.4574 | **0.5294** | `[[43457, 641], [1286, 1084]]` | **0.82** | **99.66** | — | — |
| `random_forest_rul_v1` | RUL est. | — | — | — | — | — | — | **191.68** | **257.83** |

### Per-Fold Breakdown (Exact SQLite `experiments` Rows)
- **`IMS_SET_1` held out**:
  - `baseline_rule_v1`: P=`0.0781`, R=`1.0000`, F1=`0.1449`, FA/d=`144.66`, Lead=`334.62 h`
  - `isolation_forest_v1`: P=`0.0737`, R=`1.0000`, F1=`0.1374`, FA/d=`151.62`, Lead=`341.27 h`
  - `random_forest_cls_v1`: P=`0.6192`, R=`0.7209`, F1=`0.6662`, FA/d=`2.50`, Lead=`183.56 h`
  - `random_forest_rul_v1`: MAE=`136.89 h`, RMSE=`165.12 h`
- **`IMS_SET_2` held out**:
  - `baseline_rule_v1`: P=`0.2619`, R=`1.0000`, F1=`0.4151`, FA/d=`11.35`, Lead=`55.67 h`
  - `isolation_forest_v1`: P=`0.0941`, R=`1.0000`, F1=`0.1720`, FA/d=`58.52`, Lead=`163.00 h`
  - `random_forest_cls_v1`: P=`0.6538`, R=`0.2297`, F1=`0.3400`, FA/d=`0.88`, Lead=`7.67 h`
  - `random_forest_rul_v1`: MAE=`27.13 h`, RMSE=`33.24 h`
- **`IMS_SET_3` held out**:
  - `baseline_rule_v1`: P=`0.3406`, R=`0.1821`, F1=`0.2373`, FA/d=`2.55`, Lead=`28.83 h`
  - `isolation_forest_v1`: P=`0.0339`, R=`0.4189`, F1=`0.0627`, FA/d=`54.60`, Lead=`1052.55 h`
  - `random_forest_cls_v1`: P=`0.6927`, R=`0.1400`, F1=`0.2329`, FA/d=`0.45`, Lead=`23.83 h`
  - `random_forest_rul_v1`: MAE=`291.97 h`, RMSE=`360.72 h`

---

## 4. Key Insights & Honest Scientific Limitations
1. **Multivariate Random Forest sharply cuts false alarms**: vs. Isolation Forest (`70.34 FA/day`, `F1=0.1104`) and the statistical rule baseline (`25.94 FA/day`, `F1=0.1615`), `random_forest_cls_v1` achieves **`0.82 FA/day`** and **`Precision=0.6284`**, **`F1=0.5294`** — while still flagging lower recall (`0.4574`) on unseen runs (`0.2297` on Set 2, `0.1400` on Set 3).
2. **Severe RUL extrapolation limitation (NOT hidden)**:
   - Tree regressors (`RandomForestRegressor`) compute convex averages of training leaf values and **cannot extrapolate past the training range**.
   - On `IMS_SET_3` (`IMS-S3-B3`, lifespan `1,052.55 h`), training runs (Sets 1 + 2) top out at **`341.27 h`** — **`4,272 / 6,323`** (`67.6%`) test rows exceed the training ceiling, capping predictions at **`325.79 h`** (`MAE=291.97 h`, `RMSE=360.72 h`).
   - Conversely, on `IMS_SET_1` (`341.27 h`), Set 3 sits inside training, lifting early predictions to `912.22 h` (`MAE=136.89 h`).
   - Only **4 failed bearings** exist across 3 test sessions — RUL outputs must be framed strictly as rough indicative estimates with explicit uncertainty warnings.
3. **Mechanical cross-coupling at end of life**: In the 12 latest out-of-fold predictions (`predictions` table), **all 4 documented failed bearings** score `high`/`critical` (`S1-B3: 0.9861`, `S1-B4: 0.9681`, `S2-B1: 0.6174`, `S3-B3: 0.9398`), while several non-failed **same-shaft sibling bearings** (`S3-B1`, `S3-B2`, `S3-B4`, `S1-B1`, `S1-B2`) also score `high`/`critical` at the exact final snapshot due to severe shaft-transmitted vibration.
4. **Laboratory-rig generalization limit**: Constant `2,000 RPM` and constant `6,000 lbs` radial load; vibration-only (`temperature_c` and `motor_current_a` remain `NULL`). May not generalize to variable-duty workshop machinery.
5. **Channel asymmetry**: Set 1 records 2 orthogonal axes per bearing (`8` channels); Sets 2 and 3 record 1 axis (`4` channels).

---

## 5. Top Random Forest Feature Importances
1. `rms_roll_mean_6`: `0.10703`
2. `spectral_energy`: `0.10138`
3. `std`: `0.10037`
4. `rms_ratio_to_baseline`: `0.09935`
5. `rms_roll_mean_36`: `0.09308`
6. `rms_roll_max_6`: `0.07369`
7. `band_energy_500_2000_hz`: `0.07246`
8. `band_energy_2000_5000_hz`: `0.07091`

---

## 6. Visualizations Generated (`reports/stage5_ml/`)
- [01_model_comparison.png](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/reports/stage5_ml/01_model_comparison.png)
- [02_confusion_matrices.png](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/reports/stage5_ml/02_confusion_matrices.png)
- [03_rf_feature_importances.png](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/reports/stage5_ml/03_rf_feature_importances.png)
- [04_rul_oof_predictions.png](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/reports/stage5_ml/04_rul_oof_predictions.png)

## 7. Automated Verification (`tests/test_stage5_ml.py`)
See command result in Stage 5 handoff summary: all 6 tests verified model loading, registry completeness, exact DB provenance (`4` models / `16` experiments / `12` explainable predictions), OOF coverage (`46,468` unique rows), charts, and unchanged Stage 3/4 counts & `IMS.zip` SHA-256.

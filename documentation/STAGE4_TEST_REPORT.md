# Stage 4 Automated Test Report

## Command Executed
```text
python -m pytest tests/test_stage4_features.py -v
```

## Result Summary
- **Passed**: **13 / 13**
- **Failed**: **0**
- **Duration**: `12.79s`
- **Warnings**: 80 benign `DeprecationWarning` messages inside `test_strict_causality_no_future_data_leakage` from `pd.Timedelta(minutes=10 * i)` (test fixture only; does not affect feature values).

## Detailed Test Matrix

| Test | Category | Result |
| --- | --- | --- |
| `test_original_raw_archive_sha256_unchanged` | Raw immutability | **PASSED** |
| `test_original_snapshot_and_channel_counts_unchanged` | DB raw integrity (`9,464` / `46,480` / `46,480`) | **PASSED** |
| `test_foreign_key_and_sqlite_integrity` | SQLite `integrity_check` & `foreign_key_check` | **PASSED** |
| `test_feature_calculation_correctness_analytic_sine` | Analytic sine wave math validation | **PASSED** |
| `test_independent_real_nasa_ims_waveform_validation` | Live re-read of `IMS_SET_2` seq `500` ch `1` (`rel=1e-9`) | **PASSED** |
| `test_sampling_frequency_and_fft_bin_bounds` | `20 kHz`, `df = 0.9765625 Hz`, Nyquist `10 kHz` | **PASSED** |
| `test_numerical_stability_edge_cases` | Zero, constant, and NaN/Inf isolated signals | **PASSED** |
| `test_null_missing_and_finite_audit` | `0` NULL/NaN/Inf in core features; `0` dropped | **PASSED** |
| `test_shutdown_rows_flagged_not_deleted` | `12` shutdown rows preserved & flagged | **PASSED** |
| `test_duplicate_feature_prevention_csv_and_db` | `0` dupes + DB `UNIQUE` constraint enforced | **PASSED** |
| `test_timestamp_traceability_and_provenance` | `nasa_ims` only, `is_synthetic=0`, exact timestamp/ID match | **PASSED** |
| `test_strict_causality_no_future_data_leakage` | Counterfactual future-spike perturbation (`rtol=1e-12`) | **PASSED** |
| `test_eda_charts_and_summary_generated` | All 10 PNG charts & summary JSON verified | **PASSED** |

## Scope Compliance Check
- **Stage 5 started?**: NO (zero ML models trained, zero `model_versions` / `experiments` / `predictions` rows).
  > This statement reflects the project state when this report was written at 18:58:14. A subsequent premature Stage 5 run was reported at 19:07. Therefore, this statement must not be interpreted as the status after 19:07.
- **Frontend modified?**: NO.
- **External / synthetic datasets used?**: NO.
- **Original raw files modified?**: NO (`IMS.zip` SHA-256 unchanged).

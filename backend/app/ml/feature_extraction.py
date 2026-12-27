"""Reusable, leakage-free vibration signal feature extraction module.

Designed for Stage 4 EDA/preprocessing and reused verbatim in Stage 5/7 ML
training and inference to prevent train/serve skew.

Signal-processing conventions (NASA IMS 20 kHz, 20,480 samples/snapshot):
- No bandpass/smoothing filter is applied to raw waveforms so real bearing
  defect impulses remain unaltered.
- Pearson kurtosis is used (Gaussian reference = 3.0; higher = impulsiveness).
- AC-coupled spectrum (mean removed strictly inside the FFT call) is used for
  frequency-domain features so DC sensor offset cannot dominate bin 0 Hz.
- Constant/zero-variance signals and zero denominators return None (NULL) safely.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy.stats import kurtosis as scipy_kurtosis
from scipy.stats import skew as scipy_skew

PREPROCESSING_VERSION = "ims_v1.0"
DEFAULT_FS_HZ = 20000.0
SHUTDOWN_RMS_THRESHOLD_G = 0.01
GAP_RESTART_SECONDS = 1800.0
BASELINE_WINDOW_SIZE = 50


def _safe_float(val: float) -> float | None:
    """Convert numeric scalar to Python float, returning None if NaN/Inf."""
    f = float(val)
    return f if math.isfinite(f) else None


def _safe_div(num: float, den: float) -> float | None:
    if not math.isfinite(den) or den == 0.0:
        return None
    return _safe_float(num / den)


def extract_waveform_features(
    signal: np.ndarray,
    fs_hz: float = DEFAULT_FS_HZ,
) -> dict[str, float | None]:
    """Compute time-domain and FFT frequency-domain features from a 1D raw waveform.

    Does NOT mutate `signal`. Preserves NaN/Inf safety: non-finite values are
    dropped ONLY from the local calculation copy and counted as `dropped_nonfinite`.
    """
    arr = np.asarray(signal, dtype=np.float64)
    total_len = int(arr.size)
    finite_mask = np.isfinite(arr)
    dropped = total_len - int(finite_mask.sum())
    x = arr[finite_mask] if dropped > 0 else arr

    n = int(x.size)
    if n == 0:
        return {
            "sample_count_valid": 0,
            "dropped_nonfinite": dropped,
            "mean": None,
            "std": None,
            "variance": None,
            "rms": None,
            "min": None,
            "max": None,
            "peak_to_peak": None,
            "peak_abs": None,
            "energy": None,
            "skewness": None,
            "kurtosis": None,
            "crest_factor": None,
            "impulse_factor": None,
            "shape_factor": None,
            "dominant_freq_hz": None,
            "spectral_energy": None,
            "spectral_centroid_hz": None,
            "freq_resolution_hz": None,
            "nyquist_hz": _safe_float(fs_hz / 2.0),
            "band_energy_0_500_hz": None,
            "band_energy_500_2000_hz": None,
            "band_energy_2000_5000_hz": None,
            "band_energy_5000_10000_hz": None,
            "is_constant_signal": True,
        }

    mean_v = float(np.mean(x))
    centered = x - mean_v
    var_v = float(np.mean(centered * centered))
    std_v = math.sqrt(max(var_v, 0.0))
    energy_v = float(np.mean(x * x))
    rms_v = math.sqrt(max(energy_v, 0.0))
    min_v = float(np.min(x))
    max_v = float(np.max(x))
    ptp_v = max_v - min_v
    abs_x = np.abs(x)
    peak_abs_v = float(np.max(abs_x))
    mean_abs_v = float(np.mean(abs_x))

    is_constant = std_v == 0.0

    # Higher-order moments: Pearson kurtosis (fisher=False, normal=3.0)
    if is_constant or n < 3:
        skew_v: float | None = None
        kurt_v: float | None = None
    else:
        skew_v = _safe_float(float(scipy_skew(x, bias=True)))
        kurt_v = _safe_float(float(scipy_kurtosis(x, fisher=False, bias=True)))

    crest_v = _safe_div(peak_abs_v, rms_v)
    impulse_v = _safe_div(peak_abs_v, mean_abs_v)
    shape_v = _safe_div(rms_v, mean_abs_v)

    # Frequency-domain features on AC-coupled signal (mean removed only inside FFT)
    if n < 2 or fs_hz <= 0.0:
        dom_freq = None
        spec_energy = None
        spec_centroid = None
        df_hz = None
        b0 = b1 = b2 = b3 = None
    else:
        fft_vals = np.fft.rfft(centered)
        freqs = np.fft.rfftfreq(n, d=1.0 / fs_hz)
        # Single-sided amplitude spectrum scaling for AC bins (k >= 1)
        mags = np.abs(fft_vals) / n
        if mags.size > 2:
            mags_ac = mags[1:].copy()
            freqs_ac = freqs[1:]
            # Double interior bins (not Nyquist if n is even) for energy conservation
            if n % 2 == 0 and mags_ac.size > 1:
                psd = (2.0 * (np.abs(fft_vals[1:-1]) ** 2)) / (n * n)
                nyq_p = (np.abs(fft_vals[-1]) ** 2) / (n * n)
                power_ac = np.concatenate([psd, [nyq_p]])
            else:
                power_ac = (2.0 * (np.abs(fft_vals[1:]) ** 2)) / (n * n)
        else:
            mags_ac = mags[1:]
            freqs_ac = freqs[1:]
            power_ac = (np.abs(fft_vals[1:]) ** 2) / (n * n)

        df_hz = _safe_float(fs_hz / n)
        spec_energy = _safe_float(float(np.sum(power_ac)))
        mag_sum = float(np.sum(mags_ac))
        if mag_sum == 0.0 or is_constant:
            dom_freq = None
            spec_centroid = None
        else:
            dom_idx = int(np.argmax(mags_ac))
            dom_freq = _safe_float(float(freqs_ac[dom_idx]))
            spec_centroid = _safe_float(float(np.sum(freqs_ac * mags_ac) / mag_sum))

        def _band_energy(lo: float, hi: float) -> float | None:
            mask = (freqs_ac > lo) & (freqs_ac <= hi)
            if not np.any(mask):
                return 0.0
            return _safe_float(float(np.sum(power_ac[mask])))

        b0 = _band_energy(0.0, 500.0)
        b1 = _band_energy(500.0, 2000.0)
        b2 = _band_energy(2000.0, 5000.0)
        b3 = _band_energy(5000.0, fs_hz / 2.0)

    return {
        "sample_count_valid": n,
        "dropped_nonfinite": dropped,
        "mean": _safe_float(mean_v),
        "std": _safe_float(std_v),
        "variance": _safe_float(var_v),
        "rms": _safe_float(rms_v),
        "min": _safe_float(min_v),
        "max": _safe_float(max_v),
        "peak_to_peak": _safe_float(ptp_v),
        "peak_abs": _safe_float(peak_abs_v),
        "energy": _safe_float(energy_v),
        "skewness": skew_v,
        "kurtosis": kurt_v,
        "crest_factor": crest_v,
        "impulse_factor": impulse_v,
        "shape_factor": shape_v,
        "dominant_freq_hz": dom_freq,
        "spectral_energy": spec_energy,
        "spectral_centroid_hz": spec_centroid,
        "freq_resolution_hz": df_hz,
        "nyquist_hz": _safe_float(fs_hz / 2.0),
        "band_energy_0_500_hz": b0,
        "band_energy_500_2000_hz": b1,
        "band_energy_2000_5000_hz": b2,
        "band_energy_5000_10000_hz": b3,
        "is_constant_signal": bool(is_constant),
    }


def add_causal_temporal_features(df: Any) -> Any:
    """Add strictly causal (past-only, zero future leakage) rolling and baseline features.

    Expects a pandas DataFrame sorted by (machine_id, channel_number, sequence_index).
    Original measured columns are never modified.
    """
    import pandas as pd

    out = df.copy()
    out = out.sort_values(["machine_id", "channel_number", "sequence_index"]).reset_index(drop=True)

    # Shutdown flag: all channels in the same snapshot have rms < SHUTDOWN_RMS_THRESHOLD_G
    snap_max_rms = out.groupby("snapshot_id")["rms"].transform("max")
    out["is_likely_shutdown"] = snap_max_rms < SHUTDOWN_RMS_THRESHOLD_G
    out["is_gap_restart"] = out["seconds_since_prev_snapshot"].fillna(0.0) > GAP_RESTART_SECONDS

    # Elapsed wall-clock hours per test run from actual start timestamp
    out["measured_at_dt"] = pd.to_datetime(out["measured_at"])
    run_start = out.groupby("test_run_id")["measured_at_dt"].transform("min")
    out["wall_clock_hours_elapsed"] = (out["measured_at_dt"] - run_start).dt.total_seconds() / 3600.0

    # Active runtime hours excluding pause gaps >30 min and shutdown snapshots
    grp_cols = ["machine_id", "channel_number"]
    active_dt_sec = out["seconds_since_prev_snapshot"].fillna(0.0).copy()
    active_dt_sec = active_dt_sec.where(~out["is_gap_restart"], 0.0)
    active_dt_sec = active_dt_sec.where(~out["is_likely_shutdown"], 0.0)
    out["_active_dt_hr"] = active_dt_sec / 3600.0
    out["active_runtime_hours"] = out.groupby(grp_cols)["_active_dt_hr"].cumsum()
    out.drop(columns=["_active_dt_hr"], inplace=True)

    # Strictly causal rolling features (trailing window only, NEVER looks ahead)
    # Use active RMS series (NaN for shutdown snapshots so shutdown never biases rolling mean)
    out["_active_rms"] = out["rms"].where(~out["is_likely_shutdown"], np.nan)
    grouped_rms = out.groupby(grp_cols)["_active_rms"]

    out["rms_roll_mean_6"] = grouped_rms.transform(lambda s: s.rolling(6, min_periods=1).mean())
    out["rms_roll_std_6"] = grouped_rms.transform(lambda s: s.rolling(6, min_periods=2).std(ddof=0))
    out["rms_roll_max_6"] = grouped_rms.transform(lambda s: s.rolling(6, min_periods=1).max())
    out["rms_roll_mean_36"] = grouped_rms.transform(lambda s: s.rolling(36, min_periods=1).mean())

    # Causal first difference and time-normalized rate of change (per hour)
    prev_rms = grouped_rms.shift(1)
    out["rms_delta_1"] = out["_active_rms"] - prev_rms
    valid_rate = (~out["is_gap_restart"]) & (~out["is_likely_shutdown"]) & (out["seconds_since_prev_snapshot"] > 0)
    out["rms_rate_per_hour"] = np.where(
        valid_rate,
        out["rms_delta_1"] / (out["seconds_since_prev_snapshot"] / 3600.0),
        np.nan,
    )

    # Causal healthy baseline computed STRICTLY from each channel's first 50 active snapshots [0..49]
    out["_pos_in_ch"] = out.groupby(grp_cols).cumcount()
    baseline_mask = (out["_pos_in_ch"] < BASELINE_WINDOW_SIZE) & (~out["is_likely_shutdown"])
    base_stats = (
        out.loc[baseline_mask]
        .groupby(grp_cols)["rms"]
        .agg(baseline_mean_rms="mean", baseline_std_rms=lambda s: float(np.std(s, ddof=0)))
        .reset_index()
    )
    out = out.merge(base_stats, on=grp_cols, how="left")

    # Apply baseline only strictly causally (baseline itself is valid after its own obs;
    # for observations inside [0..49], use expanding causal mean/std to prevent ANY intra-window lookahead!)
    exp_mean = grouped_rms.transform(lambda s: s.expanding(min_periods=1).mean())
    exp_std = grouped_rms.transform(lambda s: s.expanding(min_periods=2).std(ddof=0))
    eff_mean = np.where(out["_pos_in_ch"] < BASELINE_WINDOW_SIZE, exp_mean, out["baseline_mean_rms"])
    eff_std = np.where(out["_pos_in_ch"] < BASELINE_WINDOW_SIZE, exp_std, out["baseline_std_rms"])
    out["baseline_mean_rms"] = eff_mean
    out["baseline_std_rms"] = eff_std

    out["rms_ratio_to_baseline"] = np.where(
        (out["baseline_mean_rms"] > 0) & (~out["is_likely_shutdown"]),
        out["rms"] / out["baseline_mean_rms"],
        np.nan,
    )
    out["baseline_zscore"] = np.where(
        (out["baseline_std_rms"] > 0) & (~out["is_likely_shutdown"]),
        (out["rms"] - out["baseline_mean_rms"]) / out["baseline_std_rms"],
        np.nan,
    )

    # Candidate anomaly flag (purely exploratory causal threshold, NOT an ML prediction)
    out["is_candidate_anomaly"] = (out["baseline_zscore"] > 3.0) & (~out["is_likely_shutdown"])
    # Quality flag preserving original records without deletion
    out["quality_flag"] = np.where(
        out["is_likely_shutdown"],
        "post_failure_noise_floor",
        np.where(
            out["is_gap_restart"],
            "post_gap_restart",
            np.where(out["is_constant_signal"], "constant_signal", "ok"),
        ),
    )

    out.drop(columns=["_active_rms", "_pos_in_ch", "measured_at_dt"], inplace=True)
    return out

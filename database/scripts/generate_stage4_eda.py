"""Stage 4 Phase 6 & 7: Authentic Exploratory Data Analysis & Bearing Degradation Charts.

Generates 10 industrial-styled PNG visualizations inside reports/stage4_eda/
STRICTLY from real NASA IMS processed features (datasets/processed/nasa_ims_features_v1.csv)
and writes datasets/processed/nasa_ims_eda_summary_v1.json.

Palette matches project design system:
- Deep Navy: #101B2D
- Industrial Blue: #246BCE
- Steel Grey: #64748B
- Off White: #F8FAFC
- Warning Amber: #F4B740
- Critical Red: #DC4545
- Success Green: #27976A
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
FEATURES_CSV = ROOT / "datasets" / "processed" / "nasa_ims_features_v1.csv"
OUT_DIR = ROOT / "reports" / "stage4_eda"
SUMMARY_JSON = ROOT / "datasets" / "processed" / "nasa_ims_eda_summary_v1.json"

NAVY = "#101B2D"
BLUE = "#246BCE"
GREY = "#64748B"
OFF_WHITE = "#F8FAFC"
AMBER = "#F4B740"
RED = "#DC4545"
GREEN = "#27976A"
COLORS = [BLUE, RED, GREEN, AMBER, "#3B82F6", "#8B5CF6", "#0D9488", "#EA580C"]

plt.rcParams.update({
    "figure.facecolor": OFF_WHITE,
    "axes.facecolor": "#FFFFFF",
    "axes.edgecolor": "#CBD5E1",
    "axes.titlecolor": NAVY,
    "axes.labelcolor": NAVY,
    "xtick.color": GREY,
    "ytick.color": GREY,
    "grid.color": "#E2E8F0",
    "grid.linestyle": "-",
    "grid.linewidth": 0.7,
    "font.size": 9.5,
    "axes.titlesize": 11.5,
    "axes.titleweight": "bold",
    "savefig.dpi": 150,
    "savefig.bbox": "tight",
})


def main() -> int:
    if not FEATURES_CSV.is_file():
        raise FileNotFoundError(f"Run run_stage4_pipeline.py first: {FEATURES_CSV}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(FEATURES_CSV)
    df["measured_at_dt"] = pd.to_datetime(df["measured_at"])
    active = df[~df["is_likely_shutdown"]].copy()

    # For multi-axis Set 1 bearings, compute per-bearing snapshot mean RMS for clean charts
    # while also keeping exact per-channel values in summary JSON
    charts_saved: list[str] = []

    def save(fig: plt.Figure, filename: str) -> None:
        path = OUT_DIR / filename
        fig.savefig(path)
        plt.close(fig)
        charts_saved.append(f"reports/stage4_eda/{filename}")

    # 1. Sensor vibration (RMS) distribution by test set
    fig, ax = plt.subplots(figsize=(9, 4.8))
    for i, (run_code, g) in enumerate(active.groupby("run_code", sort=True)):
        vals = g["rms"].dropna().clip(upper=0.5)
        ax.hist(vals, bins=60, alpha=0.55, label=f"{run_code} (n={len(g):,}, clipped at 0.5 g for visibility)", color=COLORS[i])
    ax.set_title("1. Vibration RMS Distribution by Test Session (NASA IMS, Active Snapshots)")
    ax.set_xlabel("RMS Acceleration (g)")
    ax.set_ylabel("Channel-Snapshot Count")
    ax.grid(True, axis="y")
    ax.legend(frameon=True)
    save(fig, "01_rms_distribution.png")

    # 2. RMS trend analysis across all 3 run-to-failure sessions
    fig, axes = plt.subplots(3, 1, figsize=(11, 9.2), sharex=False)
    for ax, (run_code, g) in zip(axes, active.groupby("run_code", sort=True)):
        for j, (mcode, mg) in enumerate(g.groupby("machine_code", sort=True)):
            daily = mg.groupby("sequence_index", as_index=False).agg(
                wall_hr=("wall_clock_hours_elapsed", "first"),
                rms=("rms", "mean"),
                failed=("failure_documented", "first"),
                dmg=("damage_type", "first"),
            )
            is_fail = bool(daily["failed"].iloc[0])
            lbl = f"{mcode} ({daily['dmg'].iloc[0]})" if is_fail else mcode
            ax.plot(
                daily["wall_hr"], daily["rms"],
                label=lbl,
                linewidth=1.5 if is_fail else 0.9,
                alpha=0.95 if is_fail else 0.65,
                color=[BLUE, GREY, RED, AMBER][j % 4] if run_code != "IMS_SET_2" else [RED, BLUE, GREY, GREEN][j % 4],
            )
        ax.set_title(f"{run_code}: Vibration RMS Trend vs. Elapsed Wall-Clock Hours")
        ax.set_xlabel("Elapsed Wall-Clock Hours")
        ax.set_ylabel("RMS (g)")
        ax.grid(True)
        ax.legend(loc="upper left", ncol=2, fontsize=8.5, frameon=True)
    fig.suptitle("2. NASA IMS Bearing RMS Degradation Trends (Real Measurements, 20 kHz)", fontsize=13, fontweight="bold", color=NAVY, y=1.01)
    fig.tight_layout()
    save(fig, "02_rms_trends_all_sets.png")

    # 3. Kurtosis trend analysis (failed vs sibling bearings)
    fig, axes = plt.subplots(3, 1, figsize=(11, 9.0))
    for ax, (run_code, g) in zip(axes, active.groupby("run_code", sort=True)):
        for j, (mcode, mg) in enumerate(g.groupby("machine_code", sort=True)):
            agg = mg.groupby("sequence_index", as_index=False).agg(
                wall_hr=("wall_clock_hours_elapsed", "first"),
                kurt=("kurtosis", "mean"),
                failed=("failure_documented", "first"),
            )
            is_fail = bool(agg["failed"].iloc[0])
            ax.plot(
                agg["wall_hr"], agg["kurt"],
                label=f"{mcode}{' [FAILED]' if is_fail else ''}",
                linewidth=1.3 if is_fail else 0.8,
                alpha=0.92 if is_fail else 0.55,
                color=[BLUE, GREY, RED, AMBER][j % 4] if run_code != "IMS_SET_2" else [RED, BLUE, GREY, GREEN][j % 4],
            )
        ax.axhline(3.0, color=NAVY, linestyle="--", linewidth=0.9, label="Gaussian ref (3.0)")
        ax.set_title(f"{run_code}: Pearson Kurtosis Over Time")
        ax.set_xlabel("Elapsed Wall-Clock Hours")
        ax.set_ylabel("Kurtosis")
        ax.grid(True)
        ax.legend(loc="upper left", ncol=3, fontsize=8, frameon=True)
    fig.suptitle("3. Pearson Kurtosis Trend Analysis (Impulsiveness Indicator)", fontsize=13, fontweight="bold", color=NAVY, y=1.01)
    fig.tight_layout()
    save(fig, "03_kurtosis_trends.png")

    # 4. Skewness distribution
    fig, ax = plt.subplots(figsize=(9, 4.6))
    for i, (run_code, g) in enumerate(active.groupby("run_code", sort=True)):
        ax.hist(g["skewness"].dropna().clip(-2, 2), bins=70, alpha=0.55, label=run_code, color=COLORS[i])
    ax.axvline(0.0, color=NAVY, linestyle="--", linewidth=1.0, label="Symmetric (0.0)")
    ax.set_title("4. Skewness Distribution Across Test Sessions (Clipped to [-2, 2] for Display)")
    ax.set_xlabel("Skewness")
    ax.set_ylabel("Channel-Snapshot Count")
    ax.grid(True, axis="y")
    ax.legend(frameon=True)
    save(fig, "04_skewness_distribution.png")

    # 5. Crest-factor analysis by bearing (boxplot)
    fig, ax = plt.subplots(figsize=(11.5, 5.2))
    order = sorted(active["machine_code"].unique())
    data_cf = [active.loc[active["machine_code"] == m, "crest_factor"].dropna().values for m in order]
    bp = ax.boxplot(data_cf, tick_labels=order, showfliers=False, patch_artist=True)
    fail_set = set(active.loc[active["failure_documented"], "machine_code"].unique())
    for patch, m in zip(bp["boxes"], order):
        patch.set_facecolor(RED if m in fail_set else BLUE)
        patch.set_alpha(0.65)
    ax.set_title("5. Crest Factor Distribution by Bearing (Red = Documented Failure; Outliers Hidden for Scale)")
    ax.set_xlabel("Bearing Identifier")
    ax.set_ylabel("Crest Factor (Peak / RMS)")
    ax.tick_params(axis="x", rotation=30)
    ax.grid(True, axis="y")
    save(fig, "05_crest_factor_by_bearing.png")

    # 6. Frequency-domain band energy comparison (early healthy vs final 10% for failed bearings)
    failed_codes = sorted(fail_set)
    bands = [
        ("0–0.5 kHz", "band_energy_0_500_hz"),
        ("0.5–2 kHz", "band_energy_500_2000_hz"),
        ("2–5 kHz", "band_energy_2000_5000_hz"),
        ("5–10 kHz", "band_energy_5000_10000_hz"),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.2))
    for ax, mcode in zip(axes.flat, failed_codes):
        mg = active[active["machine_code"] == mcode].sort_values("sequence_index")
        seqs = mg["sequence_index"].unique()
        early = mg[mg["sequence_index"].isin(seqs[: max(10, len(seqs) // 10)])]
        late = mg[mg["sequence_index"].isin(seqs[-max(10, len(seqs) // 10):])]
        early_means = [early[col].mean() for _, col in bands]
        late_means = [late[col].mean() for _, col in bands]
        x = np.arange(len(bands))
        w = 0.36
        ax.bar(x - w / 2, early_means, width=w, label="Early 10%", color=GREEN, alpha=0.85)
        ax.bar(x + w / 2, late_means, width=w, label="Final 10% (pre-shutdown)", color=RED, alpha=0.85)
        ax.set_xticks(x)
        ax.set_xticklabels([b for b, _ in bands])
        ax.set_title(f"{mcode} ({mg['damage_type'].iloc[0]})")
        ax.set_ylabel("Mean Band Power (g²)")
        ax.grid(True, axis="y")
        ax.legend(fontsize=8)
    fig.suptitle("6. Frequency-Domain Band Energy: Early vs. Final 10% of Life (Failed Bearings)", fontsize=13, fontweight="bold", color=NAVY, y=1.01)
    fig.tight_layout()
    save(fig, "06_frequency_band_energy.png")

    # 7. Focused bearing degradation trend: RMS ratio to causal baseline (last 48h or normalized life)
    fig, ax = plt.subplots(figsize=(10.5, 5.2))
    for i, mcode in enumerate(failed_codes):
        mg = active[active["machine_code"] == mcode].groupby("sequence_index", as_index=False).agg(
            ratio=("rms_ratio_to_baseline", "mean"),
            dmg=("damage_type", "first"),
        )
        pct_life = 100.0 * mg["sequence_index"] / max(mg["sequence_index"].max(), 1)
        ax.plot(pct_life, mg["ratio"], label=f"{mcode} ({mg['dmg'].iloc[0]})", linewidth=1.6, color=[RED, AMBER, BLUE, GREEN][i])
    ax.axhline(1.0, color=GREY, linestyle="--", linewidth=0.9, label="Healthy baseline (1.0x)")
    ax.set_title("7. Normalized Degradation Trajectory of Documented Failed Bearings")
    ax.set_xlabel("Fraction of Recorded Test Session (%)")
    ax.set_ylabel("RMS / Causal Baseline RMS (Ratio)")
    ax.set_ylim(0.5, None)
    ax.grid(True)
    ax.legend(frameon=True)
    save(fig, "07_degradation_normalized_life.png")

    # 8. Comparison across the 3 run-to-failure sessions (max/median/active hours)
    run_stats = []
    for run_code, g in df.groupby("run_code", sort=True):
        ga = g[~g["is_likely_shutdown"]]
        run_stats.append({
            "run_code": run_code,
            "snapshots": int(g["snapshot_id"].nunique()),
            "channels": int(g["channel_number"].nunique()),
            "wall_clock_hours": round(float(g["wall_clock_hours_elapsed"].max()), 2),
            "active_runtime_hours": round(float(g["active_runtime_hours"].max()), 2),
            "median_rms_g": round(float(ga["rms"].median()), 4),
            "max_rms_g": round(float(ga["rms"].max()), 4),
            "shutdown_snapshots": int(g.loc[g["is_likely_shutdown"], "snapshot_id"].nunique()),
            "gap_restart_snapshots": int(g.loc[g["is_gap_restart"], "snapshot_id"].nunique()),
            "candidate_anomaly_pct": round(100.0 * float(ga["is_candidate_anomaly"].mean()), 2),
        })
    rs_df = pd.DataFrame(run_stats)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.4))
    x = np.arange(len(rs_df))
    ax1.bar(x - 0.18, rs_df["wall_clock_hours"], width=0.36, label="Wall-clock hours", color=NAVY)
    ax1.bar(x + 0.18, rs_df["active_runtime_hours"], width=0.36, label="Active runtime hours", color=BLUE)
    ax1.set_xticks(x)
    ax1.set_xticklabels(rs_df["run_code"])
    ax1.set_ylabel("Hours")
    ax1.set_title("Session Duration: Wall-Clock vs. Active Runtime")
    ax1.grid(True, axis="y")
    ax1.legend()

    ax2.bar(x - 0.18, rs_df["median_rms_g"], width=0.36, label="Median RMS (g)", color=GREEN)
    ax2.bar(x + 0.18, rs_df["max_rms_g"], width=0.36, label="Max RMS (g)", color=RED)
    ax2.set_xticks(x)
    ax2.set_xticklabels(rs_df["run_code"])
    ax2.set_ylabel("Acceleration RMS (g)")
    ax2.set_title("Vibration Amplitude Summary by Session")
    ax2.grid(True, axis="y")
    ax2.legend()
    fig.suptitle("8. Cross-Session Comparison (NASA IMS Sets 1, 2, and 3)", fontsize=13, fontweight="bold", color=NAVY, y=1.02)
    fig.tight_layout()
    save(fig, "08_session_comparison.png")

    # 9. Anomaly flag distribution by bearing (causal z-score > 3.0)
    anom = active.groupby("machine_code", as_index=False).agg(
        anomaly_pct=("is_candidate_anomaly", lambda s: 100.0 * float(s.mean())),
        anomaly_count=("is_candidate_anomaly", "sum"),
        failed=("failure_documented", "first"),
    ).sort_values("machine_code")
    fig, ax = plt.subplots(figsize=(11.2, 4.8))
    bar_colors = [RED if f else STEEL for f, STEEL in zip(anom["failed"], [BLUE] * len(anom))]
    ax.bar(anom["machine_code"], anom["anomaly_pct"], color=bar_colors, alpha=0.85)
    ax.set_title("9. Candidate Anomaly Rate by Bearing (Causal Baseline z-score > 3.0; Red = Documented Failure)")
    ax.set_xlabel("Bearing Identifier")
    ax.set_ylabel("Flagged Channel-Snapshots (%)")
    ax.tick_params(axis="x", rotation=30)
    ax.grid(True, axis="y")
    save(fig, "09_anomaly_distribution.png")

    # 10. Feature correlation heatmap (numeric active features)
    corr_cols = [
        "rms", "std", "peak_to_peak", "peak_abs", "kurtosis", "skewness",
        "crest_factor", "impulse_factor", "shape_factor",
        "dominant_freq_hz", "spectral_energy", "spectral_centroid_hz",
        "band_energy_0_500_hz", "band_energy_500_2000_hz",
        "band_energy_2000_5000_hz", "band_energy_5000_10000_hz",
    ]
    corr = active[corr_cols].corr()
    fig, ax = plt.subplots(figsize=(10.5, 8.6))
    im = ax.imshow(corr.values, cmap="RdBu_r", vmin=-1.0, vmax=1.0, aspect="auto")
    ax.set_xticks(np.arange(len(corr_cols)))
    ax.set_yticks(np.arange(len(corr_cols)))
    short_lbls = [c.replace("band_energy_", "band_").replace("_hz", "") for c in corr_cols]
    ax.set_xticklabels(short_lbls, rotation=45, ha="right", fontsize=8.2)
    ax.set_yticklabels(short_lbls, fontsize=8.2)
    for r_idx in range(len(corr_cols)):
        for c_idx in range(len(corr_cols)):
            val = corr.values[r_idx, c_idx]
            ax.text(c_idx, r_idx, f"{val:.2f}", ha="center", va="center", fontsize=6.5, color="#FFFFFF" if abs(val) > 0.6 else NAVY)
    fig.colorbar(im, ax=ax, shrink=0.82, label="Pearson Correlation")
    ax.set_title("10. Feature Correlation Matrix (Active NASA IMS Measurements, n = 46,468)")
    save(fig, "10_feature_correlation_heatmap.png")

    # Early vs late comparison table per bearing for Stage 4 EDA report
    bearing_summary = []
    for mcode, mg in active.groupby("machine_code", sort=True):
        mg = mg.sort_values("sequence_index")
        seqs = mg["sequence_index"].unique()
        early = mg[mg["sequence_index"].isin(seqs[: max(10, len(seqs) // 10)])]
        late = mg[mg["sequence_index"].isin(seqs[-max(10, len(seqs) // 10):])]
        bearing_summary.append({
            "machine_code": mcode,
            "run_code": str(mg["run_code"].iloc[0]),
            "failure_documented": bool(mg["failure_documented"].iloc[0]),
            "damage_type": None if pd.isna(mg["damage_type"].iloc[0]) else str(mg["damage_type"].iloc[0]),
            "active_rows": int(len(mg)),
            "early_rms_mean_g": round(float(early["rms"].mean()), 5),
            "late_rms_mean_g": round(float(late["rms"].mean()), 5),
            "rms_growth_ratio": round(float(late["rms"].mean() / early["rms"].mean()), 3),
            "max_rms_g": round(float(mg["rms"].max()), 5),
            "early_kurtosis_mean": round(float(early["kurtosis"].mean()), 4),
            "late_kurtosis_mean": round(float(late["kurtosis"].mean()), 4),
            "max_kurtosis": round(float(mg["kurtosis"].max()), 4),
            "early_crest_mean": round(float(early["crest_factor"].mean()), 4),
            "late_crest_mean": round(float(late["crest_factor"].mean()), 4),
            "mean_spectral_centroid_hz": round(float(mg["spectral_centroid_hz"].mean()), 1),
            "candidate_anomaly_count": int(mg["is_candidate_anomaly"].sum()),
            "candidate_anomaly_pct": round(100.0 * float(mg["is_candidate_anomaly"].mean()), 2),
        })

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_rows": int(len(df)),
        "active_rows": int(len(active)),
        "shutdown_rows_flagged": int(df["is_likely_shutdown"].sum()),
        "charts_generated": charts_saved,
        "session_comparison": run_stats,
        "bearing_comparison": bearing_summary,
        "top_correlations_with_rms": {
            k: round(float(v), 4)
            for k, v in corr["rms"].drop("rms").sort_values(key=lambda s: s.abs(), ascending=False).head(8).items()
        },
    }
    SUMMARY_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"[PHASE 6-7 OK] Generated {len(charts_saved)} EDA charts and {SUMMARY_JSON.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

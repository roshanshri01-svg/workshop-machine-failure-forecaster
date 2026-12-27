"""Read-only full audit of all 9,464 authentic NASA IMS ASCII snapshots.

Does NOT touch database/workshop_forecaster.db and does NOT modify any raw file.
Extracts each verified .rar archive into a temporary directory, inspects every
single ASCII file, and reports exact totals:
- File (snapshot) count and channel record count per test set and overall
- row_count distribution (e.g., how many files have 20,480 rows vs any anomalies)
- Exact missing_value_count (blank, nan, null, na, none, non-finite)
- Exact parse_error_count (non-numeric tokens)
- First/last timestamps and any malformed filenames
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
import tempfile
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARCHIVES_DIR = ROOT / "datasets" / "raw" / "nasa_ims" / "archives"
OUT_JSON = ROOT / "datasets" / "raw" / "nasa_ims_full_audit.json"

SPECS = [
    ("IMS_SET_1", "1st_test.rar", 8),
    ("IMS_SET_2", "2nd_test.rar", 4),
    ("IMS_SET_3", "3rd_test.rar", 4),
]


def is_ims_timestamp(name: str) -> bool:
    try:
        datetime.strptime(name, "%Y.%m.%d.%H.%M.%S")
        return True
    except ValueError:
        return False


def audit_file(path: Path, expected_channels: int) -> tuple[int, int, int, int]:
    """Return (row_count, missing_value_count, parse_error_count, short_or_wide_rows)."""
    data = path.read_bytes().decode("ascii", errors="replace")
    lines = data.splitlines()
    row_count = 0
    missing = 0
    parse_errors = 0
    width_anomalies = 0

    for line in lines:
        s = line.strip()
        if not s:
            continue
        row_count += 1
        parts = s.split("\t")
        if len(parts) != expected_channels:
            width_anomalies += 1
            if len(parts) < expected_channels:
                missing += expected_channels - len(parts)
        try:
            vals = list(map(float, parts[:expected_channels]))
            for v in vals:
                if not math.isfinite(v):
                    missing += 1
        except ValueError:
            for tok in parts[:expected_channels]:
                t = tok.strip()
                if not t or t.lower() in ("nan", "null", "na", "none"):
                    missing += 1
                    continue
                try:
                    v = float(t)
                except ValueError:
                    missing += 1
                    parse_errors += 1
                    continue
                if not math.isfinite(v):
                    missing += 1

    return row_count, missing, parse_errors, width_anomalies


def main() -> int:
    t0 = time.time()
    summary: dict[str, dict] = {}
    grand_snapshots = 0
    grand_ch_records = 0
    grand_raw_rows = 0
    grand_missing = 0
    grand_parse_errors = 0
    grand_width_anomalies = 0
    grand_row_dist: Counter[int] = Counter()

    for run_code, rar_name, expected_ch in SPECS:
        rar_path = ARCHIVES_DIR / rar_name
        print(f"[AUDIT] Extracting {rar_name} to temp dir...", flush=True)
        with tempfile.TemporaryDirectory(prefix=f"audit_{run_code}_") as td:
            td_path = Path(td)
            proc = subprocess.run(["tar", "-xf", str(rar_path), "-C", str(td_path)], capture_output=True, text=True)
            if proc.returncode != 0:
                raise RuntimeError(f"Failed extracting {rar_name}: {proc.stderr.strip()}")

            all_files = sorted([p for p in td_path.rglob("*") if p.is_file()], key=lambda p: p.name)
            ts_files = [p for p in all_files if is_ims_timestamp(p.name)]
            non_ts = [p.name for p in all_files if not is_ims_timestamp(p.name)]

            row_dist: Counter[int] = Counter()
            set_rows = 0
            set_missing = 0
            set_errors = 0
            set_width = 0
            anomaly_files: list[dict] = []

            for i, fp in enumerate(ts_files, 1):
                rc, mc, pe, wa = audit_file(fp, expected_ch)
                row_dist[rc] += 1
                set_rows += rc
                set_missing += mc
                set_errors += pe
                set_width += wa
                if rc != 20480 or mc > 0 or pe > 0 or wa > 0:
                    if len(anomaly_files) < 20:
                        anomaly_files.append({
                            "file": fp.relative_to(td_path).as_posix(),
                            "row_count": rc,
                            "missing": mc,
                            "parse_errors": pe,
                            "width_anomalies": wa,
                        })
                if i % 1000 == 0 or i == len(ts_files):
                    print(f"  [{run_code}] audited {i}/{len(ts_files)} files ({time.time() - t0:.1f}s)", flush=True)

            ch_records = len(ts_files) * expected_ch
            summary[run_code] = {
                "archive": rar_name,
                "channels": expected_ch,
                "snapshot_files": len(ts_files),
                "non_timestamp_files": non_ts,
                "channel_records": ch_records,
                "first_file": ts_files[0].relative_to(td_path).as_posix() if ts_files else None,
                "last_file": ts_files[-1].relative_to(td_path).as_posix() if ts_files else None,
                "total_sample_rows": set_rows,
                "row_count_distribution": {str(k): v for k, v in sorted(row_dist.items())},
                "missing_value_count": set_missing,
                "parse_error_count": set_errors,
                "width_anomaly_rows": set_width,
                "sample_anomalies": anomaly_files,
            }
            grand_snapshots += len(ts_files)
            grand_ch_records += ch_records
            grand_raw_rows += set_rows
            grand_missing += set_missing
            grand_parse_errors += set_errors
            grand_width_anomalies += set_width
            grand_row_dist.update(row_dist)

    report = {
        "audited_at_utc": datetime.now(timezone.utc).isoformat(),
        "read_only": True,
        "production_db_modified": False,
        "totals": {
            "snapshot_files": grand_snapshots,
            "channel_records": grand_ch_records,
            "total_sample_rows": grand_raw_rows,
            "row_count_distribution": {str(k): v for k, v in sorted(grand_row_dist.items())},
            "missing_value_count": grand_missing,
            "parse_error_count": grand_parse_errors,
            "width_anomaly_rows": grand_width_anomalies,
            "elapsed_seconds": round(time.time() - t0, 2),
        },
        "sets": summary,
    }
    OUT_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\n=== FULL AUDIT COMPLETE ===")
    print(json.dumps(report["totals"], indent=2))
    print(f"Saved: {OUT_JSON}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

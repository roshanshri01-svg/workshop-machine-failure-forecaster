"""Stage 3 authentic NASA IMS bearing dataset ingestion script.

Reads ONLY the verified official NASA IMS raw ASCII files inside:
  datasets/raw/nasa_ims/archives/{1st_test.rar, 2nd_test.rar, 3rd_test.rar}

Guarantees:
- Never modifies raw archive files inside datasets/raw/.
- Extracts temporarily to an OS temp directory, parses raw ASCII cleanly, and removes temp files.
- Preserves ALL 9,464 original snapshot entries in raw_snapshots with SHA-256 checksums,
  exact archive/member paths, verbatim first/last lines, and wall-clock timestamps.
- Inserts ALL 46,480 per-snapshot per-channel authentic records in sensor_measurements
  (2,156*8 + 984*4 + 6,324*4 = 46,480), preserving missing/invalid tokens strictly as NULL.
- Registers pending metadata rows for Paderborn (HTTP 503) and FEMTO-ST (hold_security_review)
  with ZERO sensor records so multi-dataset architecture is explicit and honest.
- Writes an immutable IngestionLog audit record.
- Fully idempotent: safe to re-run without duplicating rows.

Execute ONLY after schema review/approval (Requirement #9).
"""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select

from app.config import Config
from app.db import Base, create_db_engine, create_session_factory, session_scope
from app.models import (
    Dataset,
    IngestionLog,
    Machine,
    RawSnapshot,
    SensorMeasurement,
    TestRun,
)

SCRIPT_NAME = "ingest_nasa_ims.py"
SCRIPT_VERSION = "1.0.0"
MANIFEST_PATH = ROOT / "datasets" / "raw" / "dataset_manifest.json"
VERIFICATION_PATH = ROOT / "datasets" / "raw" / "verification_report.json"

NASA_TEST_RUNS: list[dict[str, Any]] = [
    {
        "run_code": "IMS_SET_1",
        "display_name": "NASA IMS Test Set 1 (4 Bearings, Dual-Axis)",
        "archive_filename": "1st_test.rar",
        "internal_folder_prefix": "1st_test/",
        "operating_rpm": 2000.0,
        "radial_load_n": 26689.33,  # 6000 lbf = 26,689.33 N
        "radial_load_note": "6000 lbs constant radial load (spring mechanism)",
        "sampling_rate_hz": 20000.0,
        "nominal_interval_sec": 600,
        "channel_count": 8,
        "documented_snapshot_count": 2156,
        "discrepancy_note": "First 43 files recorded every 5 minutes; subsequent files nominally every 10 minutes (with overnight/weekend restarts).",
        "is_run_to_failure": True,
        "outcome_summary": "Inner race defect occurred in Bearing 3; roller element defect occurred in Bearing 4 (>100M revolutions).",
        "bearings": [
            {"code": "IMS-S1-B1", "label": "Bearing 1", "channels": [(1, "x"), (2, "y")], "damage": None, "failed": False},
            {"code": "IMS-S1-B2", "label": "Bearing 2", "channels": [(3, "x"), (4, "y")], "damage": None, "failed": False},
            {"code": "IMS-S1-B3", "label": "Bearing 3", "channels": [(5, "x"), (6, "y")], "damage": "inner_race_defect", "failed": True},
            {"code": "IMS-S1-B4", "label": "Bearing 4", "channels": [(7, "x"), (8, "y")], "damage": "roller_element_defect", "failed": True},
        ],
    },
    {
        "run_code": "IMS_SET_2",
        "display_name": "NASA IMS Test Set 2 (4 Bearings, Single-Axis)",
        "archive_filename": "2nd_test.rar",
        "internal_folder_prefix": "2nd_test/",
        "operating_rpm": 2000.0,
        "radial_load_n": 26689.33,
        "radial_load_note": "6000 lbs constant radial load (spring mechanism)",
        "sampling_rate_hz": 20000.0,
        "nominal_interval_sec": 600,
        "channel_count": 4,
        "documented_snapshot_count": 984,
        "discrepancy_note": None,
        "is_run_to_failure": True,
        "outcome_summary": "Outer race failure occurred in Bearing 1.",
        "bearings": [
            {"code": "IMS-S2-B1", "label": "Bearing 1", "channels": [(1, "single_axis")], "damage": "outer_race_failure", "failed": True},
            {"code": "IMS-S2-B2", "label": "Bearing 2", "channels": [(2, "single_axis")], "damage": None, "failed": False},
            {"code": "IMS-S2-B3", "label": "Bearing 3", "channels": [(3, "single_axis")], "damage": None, "failed": False},
            {"code": "IMS-S2-B4", "label": "Bearing 4", "channels": [(4, "single_axis")], "damage": None, "failed": False},
        ],
    },
    {
        "run_code": "IMS_SET_3",
        "display_name": "NASA IMS Test Set 3 (4 Bearings, Single-Axis)",
        "archive_filename": "3rd_test.rar",
        "internal_folder_prefix": "4th_test/txt/",
        "operating_rpm": 2000.0,
        "radial_load_n": 26689.33,
        "radial_load_note": "6000 lbs constant radial load (spring mechanism)",
        "sampling_rate_hz": 20000.0,
        "nominal_interval_sec": 600,
        "channel_count": 4,
        "documented_snapshot_count": 4448,
        "discrepancy_note": (
            "Official NASA IMS PDF lists 4,448 files ending 2004-04-04 19:01:57. "
            "The actual official IMS.zip/3rd_test.rar stores 6,324 ASCII files under '4th_test/txt/' "
            "extending to 2004-04-18 02:32:55. All 6,324 unmodified files are preserved."
        ),
        "is_run_to_failure": True,
        "outcome_summary": "Outer race failure occurred in Bearing 3.",
        "bearings": [
            {"code": "IMS-S3-B1", "label": "Bearing 1", "channels": [(1, "single_axis")], "damage": None, "failed": False},
            {"code": "IMS-S3-B2", "label": "Bearing 2", "channels": [(2, "single_axis")], "damage": None, "failed": False},
            {"code": "IMS-S3-B3", "label": "Bearing 3", "channels": [(3, "single_axis")], "damage": "outer_race_failure", "failed": True},
            {"code": "IMS-S3-B4", "label": "Bearing 4", "channels": [(4, "single_axis")], "damage": None, "failed": False},
        ],
    },
]


def parse_ims_timestamp(filename: str) -> datetime | None:
    """Parse NASA IMS snapshot filename timestamp 'YYYY.MM.DD.HH.MM.SS'."""
    try:
        return datetime.strptime(filename, "%Y.%m.%d.%H.%M.%S")
    except ValueError:
        return None


def parse_snapshot_file(file_path: Path, expected_channels: int) -> dict[str, Any]:
    """Read an unmodified NASA IMS ASCII snapshot and compute exact raw channel summaries.

    Preserves missing/NaN/non-numeric entries as NULL counts — never invents values.
    """
    raw_bytes = file_path.read_bytes()
    sha256_hex = hashlib.sha256(raw_bytes).hexdigest()
    text = raw_bytes.decode("ascii", errors="replace")
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    row_count = len(lines)
    first_line = lines[0] if lines else None
    last_line = lines[-1] if lines else None

    # Welford running stats per channel (memory-light, pure stdlib, numerically stable)
    count = [0] * expected_channels
    nulls = [0] * expected_channels
    mean = [0.0] * expected_channels
    m2 = [0.0] * expected_channels
    sum_sq = [0.0] * expected_channels
    vmin = [math.inf] * expected_channels
    vmax = [-math.inf] * expected_channels
    peak_abs = [0.0] * expected_channels
    first_vals: list[float | None] = [None] * expected_channels
    last_vals: list[float | None] = [None] * expected_channels
    parse_errors = 0

    for row_idx, line in enumerate(lines):
        parts = line.split("\t")
        if len(parts) < expected_channels:
            parts.extend([""] * (expected_channels - len(parts)))
        for ch in range(expected_channels):
            tok = parts[ch].strip()
            if not tok or tok.lower() in ("nan", "null", "na", "none"):
                nulls[ch] += 1
                continue
            try:
                val = float(tok)
            except ValueError:
                nulls[ch] += 1
                parse_errors += 1
                continue
            if not math.isfinite(val):
                nulls[ch] += 1
                continue

            c = count[ch] + 1
            count[ch] = c
            delta = val - mean[ch]
            mean[ch] += delta / c
            m2[ch] += delta * (val - mean[ch])
            sum_sq[ch] += val * val
            if val < vmin[ch]:
                vmin[ch] = val
            if val > vmax[ch]:
                vmax[ch] = val
            av = abs(val)
            if av > peak_abs[ch]:
                peak_abs[ch] = av
            if row_idx == 0:
                first_vals[ch] = val
            last_vals[ch] = val

    channels = []
    for ch in range(expected_channels):
        c = count[ch]
        if c == 0:
            channels.append(
                {
                    "channel_number": ch + 1,
                    "sample_count": 0,
                    "null_count": nulls[ch],
                    "first_raw_value": None,
                    "last_raw_value": None,
                    "min_value": None,
                    "max_value": None,
                    "mean_value": None,
                    "std_value": None,
                    "rms_value": None,
                    "peak_abs_value": None,
                }
            )
        else:
            variance = m2[ch] / c
            channels.append(
                {
                    "channel_number": ch + 1,
                    "sample_count": c,
                    "null_count": nulls[ch],
                    "first_raw_value": first_vals[ch],
                    "last_raw_value": last_vals[ch],
                    "min_value": vmin[ch],
                    "max_value": vmax[ch],
                    "mean_value": mean[ch],
                    "std_value": math.sqrt(max(variance, 0.0)),
                    "rms_value": math.sqrt(sum_sq[ch] / c),
                    "peak_abs_value": peak_abs[ch],
                }
            )

    return {
        "file_size_bytes": len(raw_bytes),
        "file_sha256": sha256_hex,
        "row_count": row_count,
        "missing_value_count": sum(nulls),
        "parse_error_count": parse_errors,
        "first_raw_line": first_line,
        "last_raw_line": last_line,
        "channels": channels,
    }


def ensure_verified_manifest() -> dict[str, Any]:
    if not MANIFEST_PATH.is_file() or not VERIFICATION_PATH.is_file():
        raise FileNotFoundError("Stage 2 manifest and verification_report.json are required before ingestion.")
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    ver = json.loads(VERIFICATION_PATH.read_text(encoding="utf-8"))
    nasa_ver = ver.get("results", {}).get("nasa_ims", {})
    if not nasa_ver.get("verified"):
        raise RuntimeError("NASA IMS verification_report status is not verified — aborting ingestion.")
    return manifest


def register_datasets(session, manifest: dict[str, Any]) -> Dataset:
    """Register NASA IMS (active) plus metadata-only rows for FEMTO-ST and Paderborn."""
    ds_map = manifest["datasets"]

    nasa_meta = ds_map["nasa_ims"]
    nasa = session.scalar(select(Dataset).where(Dataset.dataset_key == "nasa_ims"))
    if nasa is None:
        nasa = Dataset(
            dataset_key="nasa_ims",
            name=nasa_meta["name"],
            version="IMS-2007-official-zip",
            data_origin="authentic_public_dataset",
            is_synthetic=False,
            status="active",
            source_url=nasa_meta["official_landing_page"],
            download_url=nasa_meta["download_url"],
            license_name=nasa_meta["license_note"],
            citation=nasa_meta["citation"],
            environment_type=nasa_meta["environment_type"],
            damage_classification=nasa_meta["damage_classification"],
            collection_details=f"{nasa_meta['hardware_summary']}; {nasa_meta['sampling_summary']}",
            sampling_rate_hz=20000.0,
            measurement_units="g (acceleration)",
            archive_relative_path=nasa_meta["local_relative_path"],
            archive_size_bytes=nasa_meta["file_size_bytes"],
            archive_sha256=nasa_meta["checksums"]["sha256"],
            archive_md5=nasa_meta["checksums"]["md5"],
            limitations_json=json.dumps(nasa_meta["limitations"]),
            notes="Verified official NASA IMS archive; raw ASCII files preserved unmodified.",
        )
        session.add(nasa)
        session.flush()

    femto_meta = ds_map.get("femto_pronostia")
    if femto_meta and session.scalar(select(Dataset).where(Dataset.dataset_key == "femto_pronostia")) is None:
        session.add(
            Dataset(
                dataset_key="femto_pronostia",
                name=femto_meta["name"],
                version="PHM2012-figshare-v1",
                data_origin="authentic_public_dataset",
                is_synthetic=False,
                status="hold_security_review",
                source_url=femto_meta.get("mirror_landing_page"),
                download_url=femto_meta.get("download_url"),
                license_name=femto_meta["license_note"],
                citation=femto_meta["citation"],
                environment_type=femto_meta["environment_type"],
                damage_classification=femto_meta["damage_classification"],
                sampling_rate_hz=25600.0,
                measurement_units="g (acceleration); C (temperature where available)",
                archive_relative_path=femto_meta.get("local_relative_path"),
                archive_size_bytes=femto_meta.get("file_size_bytes"),
                archive_sha256=femto_meta.get("checksums", {}).get("sha256"),
                archive_md5=femto_meta.get("checksums", {}).get("md5"),
                limitations_json=json.dumps(femto_meta["limitations"]),
                notes="Metadata registered only. Held because Figshare .7z contains binary Python pickle files (not raw CSVs); no measurements ingested.",
            )
        )

    pb_meta = ds_map.get("paderborn_kat")
    if pb_meta and session.scalar(select(Dataset).where(Dataset.dataset_key == "paderborn_kat")) is None:
        session.add(
            Dataset(
                dataset_key="paderborn_kat",
                name=pb_meta["name"],
                version="KAt-pending",
                data_origin="authentic_public_dataset",
                is_synthetic=False,
                status="registered_pending_upstream",
                source_url=pb_meta.get("official_landing_page"),
                download_url=pb_meta.get("download_url"),
                license_name=pb_meta["license_note"],
                citation=pb_meta["citation"],
                environment_type=pb_meta["environment_type"],
                damage_classification=pb_meta["damage_classification"],
                limitations_json=json.dumps(pb_meta["limitations"]),
                notes="Metadata registered only. Official file server returned HTTP 503 during Stage 2; pending upstream availability.",
            )
        )

    session.flush()
    return nasa


def ingest_nasa_ims(database_url: str | None = None, max_files_per_run: int | None = None) -> dict[str, Any]:
    """Ingest verified NASA IMS archives into the relational database."""
    manifest = ensure_verified_manifest()
    nasa_sha = manifest["datasets"]["nasa_ims"]["checksums"]["sha256"]
    archives_dir = ROOT / "datasets" / "raw" / "nasa_ims" / "archives"

    engine = create_db_engine(database_url or Config.SQLALCHEMY_DATABASE_URI)
    Base.metadata.create_all(bind=engine)
    session_factory = create_session_factory(engine)

    t0 = time.time()
    total_snapshots = 0
    total_measurements = 0
    total_skipped = 0
    total_parse_errors = 0
    log_id: int | None = None

    with session_scope(session_factory) as session:
        nasa = register_datasets(session, manifest)
        log = IngestionLog(
            dataset_id=nasa.id,
            script_name=SCRIPT_NAME,
            script_version=SCRIPT_VERSION,
            source_checksum_sha256=nasa_sha,
            status="started",
            details=f"max_files_per_run={max_files_per_run}",
        )
        session.add(log)
        session.flush()
        log_id = log.id

    try:
        for run_cfg in NASA_TEST_RUNS:
            rar_path = archives_dir / run_cfg["archive_filename"]
            if not rar_path.is_file():
                raise FileNotFoundError(f"Missing verified raw archive: {rar_path}")

            print(f"[RUN] Processing {run_cfg['run_code']} from {rar_path.name}...", flush=True)
            with tempfile.TemporaryDirectory(prefix=f"{run_cfg['run_code']}_") as tmp_dir_str:
                tmp_dir = Path(tmp_dir_str)
                proc = subprocess.run(
                    ["tar", "-xf", str(rar_path), "-C", str(tmp_dir)],
                    capture_output=True,
                    text=True,
                )
                if proc.returncode != 0:
                    raise RuntimeError(f"Failed extracting {rar_path.name}: {proc.stderr.strip()}")

                data_files = sorted(
                    [p for p in tmp_dir.rglob("*") if p.is_file() and parse_ims_timestamp(p.name) is not None],
                    key=lambda p: p.name,
                )
                if max_files_per_run is not None:
                    data_files = data_files[:max_files_per_run]

                if not data_files:
                    raise RuntimeError(f"No timestamped ASCII files found inside {rar_path.name}")

                with session_scope(session_factory) as session:
                    nasa = session.scalar(select(Dataset).where(Dataset.dataset_key == "nasa_ims"))
                    run = session.scalar(
                        select(TestRun).where(TestRun.dataset_id == nasa.id, TestRun.run_code == run_cfg["run_code"])
                    )
                    if run is None:
                        run = TestRun(
                            dataset_id=nasa.id,
                            run_code=run_cfg["run_code"],
                            display_name=run_cfg["display_name"],
                            archive_filename=run_cfg["archive_filename"],
                            internal_folder_prefix=run_cfg["internal_folder_prefix"],
                            operating_rpm=run_cfg["operating_rpm"],
                            radial_load_n=run_cfg["radial_load_n"],
                            radial_load_note=run_cfg["radial_load_note"],
                            sampling_rate_hz=run_cfg["sampling_rate_hz"],
                            nominal_interval_sec=run_cfg["nominal_interval_sec"],
                            channel_count=run_cfg["channel_count"],
                            documented_snapshot_count=run_cfg["documented_snapshot_count"],
                            actual_snapshot_count=len(data_files),
                            discrepancy_note=run_cfg["discrepancy_note"],
                            start_timestamp_utc=parse_ims_timestamp(data_files[0].name),
                            end_timestamp_utc=parse_ims_timestamp(data_files[-1].name),
                            is_run_to_failure=run_cfg["is_run_to_failure"],
                            outcome_summary=run_cfg["outcome_summary"],
                        )
                        session.add(run)
                        session.flush()
                    else:
                        run.actual_snapshot_count = len(data_files)
                        run.start_timestamp_utc = parse_ims_timestamp(data_files[0].name)
                        run.end_timestamp_utc = parse_ims_timestamp(data_files[-1].name)

                    channel_to_machine: dict[int, tuple[int, str]] = {}
                    for b in run_cfg["bearings"]:
                        machine = session.scalar(
                            select(Machine).where(Machine.dataset_id == nasa.id, Machine.machine_code == b["code"])
                        )
                        if machine is None:
                            machine = Machine(
                                dataset_id=nasa.id,
                                test_run_id=run.id,
                                machine_code=b["code"],
                                display_name=f"{run_cfg['run_code']} — {b['label']}",
                                component_type="rolling_element_bearing",
                                bearing_model="Rexnord ZA-2115",
                                position_label=b["label"],
                                channel_mapping_json=json.dumps([{"channel": c, "axis": ax} for c, ax in b["channels"]]),
                                damage_type=b["damage"],
                                damage_origin="experimentally_accelerated_natural_wear_to_failure",
                                failure_documented=b["failed"],
                                notes="Documented from embedded NASA IMS Readme PDF." if b["failed"] else "No end-of-test failure documented in NASA IMS PDF.",
                            )
                            session.add(machine)
                            session.flush()
                        for ch_num, axis in b["channels"]:
                            channel_to_machine[ch_num] = (machine.id, axis)

                    existing_members = set(
                        session.scalars(select(RawSnapshot.source_member_path).where(RawSnapshot.test_run_id == run.id)).all()
                    )

                    run_id = run.id
                    rel_archive = f"datasets/raw/nasa_ims/archives/{run_cfg['archive_filename']}"
                    expected_channels = run_cfg["channel_count"]

                prev_ts: datetime | None = None
                batch_snaps: list[tuple[RawSnapshot, list[dict[str, Any]]]] = []
                batch_size = 200

                for seq_idx, file_path in enumerate(data_files):
                    member_path = file_path.relative_to(tmp_dir).as_posix()
                    ts = parse_ims_timestamp(file_path.name)
                    gap_sec = (ts - prev_ts).total_seconds() if (ts and prev_ts) else None
                    prev_ts = ts

                    if member_path in existing_members:
                        total_skipped += 1
                        continue

                    parsed = parse_snapshot_file(file_path, expected_channels)
                    total_parse_errors += parsed["parse_error_count"]

                    snap = RawSnapshot(
                        test_run_id=run_id,
                        sequence_index=seq_idx,
                        source_filename=file_path.name,
                        source_archive_path=rel_archive,
                        source_member_path=member_path,
                        measured_at=ts,
                        seconds_since_prev_snapshot=gap_sec,
                        file_size_bytes=parsed["file_size_bytes"],
                        file_sha256=parsed["file_sha256"],
                        row_count=parsed["row_count"],
                        channel_count=expected_channels,
                        missing_value_count=parsed["missing_value_count"],
                        parse_error_count=parsed["parse_error_count"],
                        first_raw_line=parsed["first_raw_line"],
                        last_raw_line=parsed["last_raw_line"],
                    )
                    batch_snaps.append((snap, parsed["channels"]))

                    if len(batch_snaps) >= batch_size or seq_idx == len(data_files) - 1:
                        with session_scope(session_factory) as session:
                            for s_obj, ch_list in batch_snaps:
                                session.add(s_obj)
                                session.flush()
                                for ch_info in ch_list:
                                    m_id, axis = channel_to_machine[ch_info["channel_number"]]
                                    session.add(
                                        SensorMeasurement(
                                            snapshot_id=s_obj.id,
                                            machine_id=m_id,
                                            channel_number=ch_info["channel_number"],
                                            axis_label=axis,
                                            sensor_type="accelerometer",
                                            measurement_unit="g",
                                            sequence_index=s_obj.sequence_index,
                                            measured_at=s_obj.measured_at,
                                            sample_count=ch_info["sample_count"],
                                            null_count=ch_info["null_count"],
                                            first_raw_value=ch_info["first_raw_value"],
                                            last_raw_value=ch_info["last_raw_value"],
                                            min_value=ch_info["min_value"],
                                            max_value=ch_info["max_value"],
                                            mean_value=ch_info["mean_value"],
                                            std_value=ch_info["std_value"],
                                            rms_value=ch_info["rms_value"],
                                            peak_abs_value=ch_info["peak_abs_value"],
                                            temperature_c=None,
                                            motor_current_a=None,
                                        )
                                    )
                                    total_measurements += 1
                                total_snapshots += 1
                        batch_snaps.clear()
                        if (seq_idx + 1) % 500 == 0 or seq_idx == len(data_files) - 1:
                            print(
                                f"  [{run_cfg['run_code']}] {seq_idx + 1}/{len(data_files)} snapshots "
                                f"({total_snapshots:,} inserted, {time.time() - t0:.1f}s elapsed)",
                                flush=True,
                            )

                # Explicit sanity cleanup note (TemporaryDirectory handles removal automatically)
                assert shutil.which("tar") is not None

        with session_scope(session_factory) as session:
            log = session.get(IngestionLog, log_id)
            log.snapshots_processed = total_snapshots
            log.measurements_inserted = total_measurements
            log.records_skipped_existing = total_skipped
            log.parse_errors = total_parse_errors
            log.status = "completed"
            log.finished_at_utc = datetime.now(timezone.utc)
            log.details = f"Completed in {time.time() - t0:.2f}s. Zero synthetic records inserted."

    except Exception as exc:
        with session_scope(session_factory) as session:
            log = session.get(IngestionLog, log_id)
            if log:
                log.snapshots_processed = total_snapshots
                log.measurements_inserted = total_measurements
                log.records_skipped_existing = total_skipped
                log.parse_errors = total_parse_errors
                log.status = "failed"
                log.finished_at_utc = datetime.now(timezone.utc)
                log.details = f"{type(exc).__name__}: {exc}"
        engine.dispose()
        raise

    engine.dispose()
    return {
        "status": "completed",
        "snapshots_inserted": total_snapshots,
        "measurements_inserted": total_measurements,
        "records_skipped_existing": total_skipped,
        "parse_errors": total_parse_errors,
        "elapsed_seconds": round(time.time() - t0, 2),
    }


def main() -> int:
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    result = ingest_nasa_ims(max_files_per_run=limit)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

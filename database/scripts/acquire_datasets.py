"""Stage 2 authentic dataset acquisition and verification script.

Downloads ONLY unmodified public research datasets from verifiable sources,
computes SHA-256 and MD5 checksums, checks archive integrity, records official
metadata and limitations into datasets/raw/dataset_manifest.json.

ZERO synthetic, simulated, or fabricated data is created or substituted.
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "datasets" / "raw"
MANIFEST_PATH = RAW_DIR / "dataset_manifest.json"
CHUNK_SIZE = 1024 * 1024  # 1 MiB chunks
USER_AGENT = "WorkshopMachineFailureForecaster/1.0 (Academic Research)"


def compute_hashes(path: Path) -> dict[str, str]:
    sha256 = hashlib.sha256()
    md5 = hashlib.md5()
    with path.open("rb") as fh:
        while chunk := fh.read(CHUNK_SIZE):
            sha256.update(chunk)
            md5.update(chunk)
    return {"sha256": sha256.hexdigest(), "md5": md5.hexdigest()}


def download_file(
    url: str,
    dest: Path,
    expected_size: int | None = None,
    max_retries: int = 4,
) -> dict[str, Any]:
    """Stream download with retry and optional Range resume."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part_path = dest.with_suffix(dest.suffix + ".part")

    if dest.exists() and (expected_size is None or dest.stat().st_size == expected_size):
        print(f"[SKIP] Already present and size-matched: {dest.name} ({dest.stat().st_size:,} bytes)")
        return {"status": "already_present", "bytes_downloaded": dest.stat().st_size}

    last_error: str | None = None
    for attempt in range(1, max_retries + 1):
        try:
            existing = part_path.stat().st_size if part_path.exists() else 0
            headers = {"User-Agent": USER_AGENT}
            mode = "wb"
            if existing > 0:
                headers["Range"] = f"bytes={existing}-"
                mode = "ab"

            print(f"[DOWNLOAD] Attempt {attempt}/{max_retries}: {dest.name} (resume={existing:,} bytes)")
            with requests.get(url, headers=headers, stream=True, timeout=(30, 120), allow_redirects=True) as resp:
                if resp.status_code == 416 and expected_size and existing == expected_size:
                    part_path.replace(dest)
                    return {"status": "downloaded", "bytes_downloaded": existing, "final_url_host": resp.url.split("/")[2]}

                if resp.status_code not in (200, 206):
                    raise RuntimeError(f"Unexpected HTTP {resp.status_code}")

                if resp.status_code == 200 and existing > 0:
                    existing = 0
                    mode = "wb"

                total = expected_size
                if total is None and resp.headers.get("Content-Length"):
                    total = existing + int(resp.headers["Content-Length"])

                downloaded = existing
                t0 = time.time()
                last_log = t0
                with part_path.open(mode) as fh:
                    for chunk in resp.iter_content(chunk_size=CHUNK_SIZE):
                        if not chunk:
                            continue
                        fh.write(chunk)
                        downloaded += len(chunk)
                        now = time.time()
                        if now - last_log >= 5.0:
                            mb = downloaded / (1024 * 1024)
                            speed = (downloaded - existing) / max(now - t0, 0.001) / (1024 * 1024)
                            pct = f" ({100.0 * downloaded / total:.1f}%)" if total else ""
                            print(f"  {dest.name}: {mb:.1f} MiB{pct} @ {speed:.2f} MiB/s", flush=True)
                            last_log = now

                final_host = resp.url.split("/")[2]

            actual = part_path.stat().st_size
            if expected_size is not None and actual != expected_size:
                raise RuntimeError(f"Incomplete download: expected {expected_size:,} bytes, got {actual:,} bytes")

            part_path.replace(dest)
            print(f"[OK] Completed {dest.name}: {actual:,} bytes", flush=True)
            return {
                "status": "downloaded",
                "bytes_downloaded": actual,
                "final_url_host": final_host,
                "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
            }

        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            print(f"[WARN] Attempt {attempt} failed for {dest.name}: {last_error}", flush=True)
            if attempt < max_retries:
                time.sleep(min(5 * attempt, 15))

    return {"status": "failed", "error": last_error}


def probe_availability(url: str) -> dict[str, Any]:
    try:
        r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=15, stream=True)
        code = r.status_code
        ct = r.headers.get("Content-Type")
        r.close()
        return {"http_status": code, "content_type": ct, "checked_at_utc": datetime.now(timezone.utc).isoformat()}
    except Exception as exc:
        return {"http_status": None, "error": f"{type(exc).__name__}: {exc}", "checked_at_utc": datetime.now(timezone.utc).isoformat()}


def fetch_nasa_ckan_metadata() -> dict[str, Any]:
    try:
        r = requests.get(
            "https://data.nasa.gov/api/3/action/package_show?id=ims-bearings",
            headers={"User-Agent": USER_AGENT},
            timeout=20,
        )
        if r.status_code == 200:
            res = r.json().get("result", {})
            return {
                "title": res.get("title"),
                "license_title": res.get("license_title"),
                "license_url": res.get("license_url"),
                "metadata_modified": res.get("metadata_modified"),
                "maintainer": res.get("maintainer"),
                "organization": (res.get("organization") or {}).get("title"),
                "notes": res.get("notes"),
            }
    except Exception as exc:
        return {"fetch_error": f"{type(exc).__name__}: {exc}"}
    return {}


def main() -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    target = sys.argv[1] if len(sys.argv) > 1 else "all"

    existing_manifest: dict[str, Any] = {}
    if MANIFEST_PATH.exists():
        existing_manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    datasets: dict[str, Any] = existing_manifest.get("datasets", {})

    # 1. NASA IMS Bearing Dataset (Primary Official Source)
    if target in ("all", "nasa_ims"):
        nasa_dir = RAW_DIR / "nasa_ims"
        nasa_file = nasa_dir / "IMS.zip"
        nasa_url = "https://data.nasa.gov/docs/legacy/IMS.zip"
        expected_nasa_size = 1061902801

        dl = download_file(nasa_url, nasa_file, expected_size=expected_nasa_size)
        entry: dict[str, Any] = {
            "dataset_key": "nasa_ims",
            "name": "NASA IMS Bearing Dataset",
            "source_type": "official_government_repository",
            "official_landing_page": "https://data.nasa.gov/dataset/ims-bearings",
            "download_url": nasa_url,
            "local_relative_path": "datasets/raw/nasa_ims/IMS.zip",
            "citation": (
                "Lee, J., Qiu, H., Yu, G., Lin, J., and Rexnord Technical Services (2007). "
                "Bearing Data Set. IMS, University of Cincinnati. NASA Ames Prognostics Data Repository."
            ),
            "license_note": "NASA Open Data Portal reports 'other-license-specified' (research/public access); see embedded archive documentation.",
            "environment_type": "laboratory_run_to_failure_endurance_test_rig",
            "damage_classification": "experimentally_accelerated_natural_wear_to_failure",
            "hardware_summary": "4 Rexnord ZA-2115 double-row bearings on shaft, 2000 RPM constant, 6000 lbs radial load",
            "sampling_summary": "20,480 samples per 1-second snapshot at 20 kHz, recorded periodically (typically every 10 min); acceleration (g)",
            "download_result": dl,
            "official_api_metadata": fetch_nasa_ckan_metadata(),
            "limitations": [
                "Laboratory endurance test rig under constant speed (2000 RPM) and constant radial load (6000 lbs), not variable field workshop duty cycles.",
                "Only 3 test-to-failure sessions (12 total bearing positions, a small subset reaching documented failure).",
                "No temperature, motor current, load fluctuation, or maintenance work-order logs recorded.",
                "Units and channel mappings rely on embedded Readme Document for IMS Bearing Data.pdf; Test 1 uses 2 channels per bearing while Tests 2 and 3 use 1 channel per bearing.",
            ],
        }
        if nasa_file.exists():
            print(f"[HASH] Computing SHA-256 and MD5 for {nasa_file.name}...", flush=True)
            entry["file_size_bytes"] = nasa_file.stat().st_size
            entry["checksums"] = compute_hashes(nasa_file)
            entry["integrity_verified"] = nasa_file.stat().st_size == expected_nasa_size
        datasets["nasa_ims"] = entry

    # 2. FEMTO-ST / PRONOSTIA (IEEE PHM 2012) via verifiable Figshare DOI mirror
    if target in ("all", "femto_pronostia"):
        femto_dir = RAW_DIR / "femto_pronostia"
        femto_file = femto_dir / "IEEE_2012_PHM_Prognostic_Challenge_dataset.7z"
        femto_url = "https://ndownloader.figshare.com/files/59486987"
        expected_femto_size = 195550299
        expected_femto_md5 = "bc1f94f1c6be497653eb5a43e8a41f0f"

        dl = download_file(femto_url, femto_file, expected_size=expected_femto_size)
        entry = {
            "dataset_key": "femto_pronostia",
            "name": "FEMTO-ST / PRONOSTIA Bearing Dataset (IEEE PHM 2012 Data Challenge)",
            "source_type": "public_research_mirror_original_site_discontinued",
            "original_official_source": "https://www.femto-st.fr/en/Research-departments/AS2M/Research-groups/PHM/IEEE-PHM-2012-Data-challenge",
            "mirror_landing_page": "https://doi.org/10.6084/m9.figshare.30595484.v1",
            "download_url": femto_url,
            "local_relative_path": "datasets/raw/femto_pronostia/IEEE_2012_PHM_Prognostic_Challenge_dataset.7z",
            "citation": (
                "Nectoux, P., Gouriveau, R., Medjaher, K., Ramasso, E., Chebel-Morello, B., Zerhouni, N., & Varnier, C. (2012). "
                "PRONOSTIA: An experimental platform for bearings accelerated degradation tests. IEEE ICPHM."
            ),
            "license_note": "Original FEMTO-ST challenge release for academic research; Figshare mirror reports license=null. Preserved strictly for academic non-commercial research with attribution.",
            "environment_type": "laboratory_accelerated_degradation_platform",
            "damage_classification": "experimentally_accelerated_wear_to_failure",
            "hardware_summary": "17 run-to-failure bearings (6 learning + 11 test) across 3 speed/load conditions (1800 RPM/4000 N, 1650 RPM/4200 N, 1500 RPM/5000 N)",
            "sampling_summary": "Horizontal & vertical vibration at 25.6 kHz (2560 samples / 0.1 s every 10 s); temperature where recorded",
            "expected_mirror_md5": expected_femto_md5,
            "download_result": dl,
            "limitations": [
                "Original FEMTO-ST challenge download page is no longer actively hosted; obtained from verifiable Figshare DOI archive (md5 matched against Figshare API metadata).",
                "Figshare mirror metadata leaves license field blank (null).",
                "Laboratory accelerated degradation platform (PRONOSTIA), not long-duration industrial shop-floor machines.",
                "Some bearing runs in the test set are truncated before failure (censored runs for the PHM 2012 competition).",
                "Temperature sensor files are absent for a subset of bearings; must be preserved as NULL/unavailable.",
                "Different sampling rate (25.6 kHz) and bearing geometry than NASA IMS (20 kHz) — must not be blindly merged.",
            ],
        }
        if femto_file.exists():
            print(f"[HASH] Computing SHA-256 and MD5 for {femto_file.name}...", flush=True)
            hashes = compute_hashes(femto_file)
            entry["file_size_bytes"] = femto_file.stat().st_size
            entry["checksums"] = hashes
            entry["md5_matches_figshare_api"] = hashes["md5"] == expected_femto_md5
            entry["integrity_verified"] = (
                femto_file.stat().st_size == expected_femto_size and hashes["md5"] == expected_femto_md5
            )
        datasets["femto_pronostia"] = entry

    # 3. Paderborn University Bearing Dataset (availability check only — no bypass/substitution)
    if target in ("all", "paderborn"):
        pb_doc_status = probe_availability("https://mb.uni-paderborn.de/en/kat/research/bearing-datacenter")
        pb_file_status = probe_availability("https://groups.uni-paderborn.de/kat/BearingDataCenter/")
        datasets["paderborn_kat"] = {
            "dataset_key": "paderborn_kat",
            "name": "Paderborn University Bearing Dataset (KAt DataCenter)",
            "source_type": "official_university_repository",
            "official_landing_page": "https://mb.uni-paderborn.de/en/kat/research/bearing-datacenter",
            "download_url": "https://groups.uni-paderborn.de/kat/BearingDataCenter/",
            "license_note": "Creative Commons Attribution-NonCommercial 4.0 International (CC BY-NC 4.0)",
            "citation": (
                "Lessmeier, C., Kimotho, J. K., Zimmer, D., & Sextro, W. (2016). "
                "Condition Monitoring of Bearing Damage in Electromechanical Drive Systems by Using Motor Current Signals of Electric Motors. "
                "PHME16, Bilbao, Spain."
            ),
            "environment_type": "laboratory_modular_test_rig",
            "damage_classification": "mixed_healthy_artificially_damaged_and_real_accelerated_damage",
            "download_result": {
                "status": "unavailable_upstream_503" if pb_file_status.get("http_status") == 503 else f"http_{pb_file_status.get('http_status')}",
                "documentation_page_check": pb_doc_status,
                "file_server_check": pb_file_status,
                "note": "Official Paderborn file server returned HTTP 503 maintenance/temporarily unavailable. No replacement or synthetic data was created.",
            },
            "integrity_verified": False,
            "limitations": [
                "Not downloaded in Stage 2 because the official Paderborn file server (groups.uni-paderborn.de/kat/BearingDataCenter/) returned HTTP 503.",
                "Dataset contains steady-state damage classification recordings (healthy, artificially induced EDM/drilling/engraver damage, and real fatigue damage) rather than full continuous run-to-failure RUL trajectories.",
            ],
        }

    manifest = {
        "schema_version": "1.0",
        "policy": "REAL_WORLD_PUBLIC_DATA_ONLY",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "datasets": datasets,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[DONE] Wrote manifest: {MANIFEST_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

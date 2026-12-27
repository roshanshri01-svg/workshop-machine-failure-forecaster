"""Stage 2 raw dataset integrity and authenticity verifier.

Verifies downloaded archives in datasets/raw/ against dataset_manifest.json:
- File existence and exact byte sizes
- SHA-256 and MD5 checksums (and Figshare MD5 match where recorded)
- ZIP structural integrity (testzip) and nested archive inventory for NASA IMS
- 7z magic-byte signature verification for FEMTO-ST / PRONOSTIA
- Non-destructive verification (never modifies original downloaded archives)

Writes verification results into datasets/raw/verification_report.json.
"""

from __future__ import annotations

import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "datasets" / "raw"
MANIFEST_PATH = RAW_DIR / "dataset_manifest.json"
REPORT_PATH = RAW_DIR / "verification_report.json"
CHUNK_SIZE = 1024 * 1024
SEVEN_Z_MAGIC = bytes.fromhex("377abcaf271c")


def compute_hashes(path: Path) -> dict[str, str]:
    sha256 = hashlib.sha256()
    md5 = hashlib.md5()
    with path.open("rb") as fh:
        while chunk := fh.read(CHUNK_SIZE):
            sha256.update(chunk)
            md5.update(chunk)
    return {"sha256": sha256.hexdigest(), "md5": md5.hexdigest()}


def verify_zip(path: Path) -> dict[str, Any]:
    with zipfile.ZipFile(path, "r") as zf:
        bad_member = zf.testzip()
        infos = zf.infolist()
        entries = [
            {
                "filename": info.filename,
                "file_size_bytes": info.file_size,
                "compress_size_bytes": info.compress_size,
                "crc": f"{info.CRC:08x}",
            }
            for info in infos
        ]
    return {
        "archive_type": "zip",
        "crc_test_passed": bad_member is None,
        "first_bad_member": bad_member,
        "member_count": len(entries),
        "members": entries,
    }


def verify_7z_header(path: Path) -> dict[str, Any]:
    with path.open("rb") as fh:
        magic = fh.read(6)
        fh.seek(6)
        version_bytes = fh.read(2)
    valid = magic == SEVEN_Z_MAGIC
    major, minor = (version_bytes[0], version_bytes[1]) if len(version_bytes) == 2 else (None, None)
    return {
        "archive_type": "7z",
        "magic_hex": magic.hex(),
        "magic_valid": valid,
        "format_version": f"{major}.{minor}" if major is not None else None,
        "note": "7z CRC body extraction verification requires py7zr or 7z CLI.",
    }


def main() -> int:
    if not MANIFEST_PATH.exists():
        raise FileNotFoundError(f"Manifest not found: {MANIFEST_PATH}")

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    results: dict[str, Any] = {}

    for key, entry in manifest.get("datasets", {}).items():
        rel_path = entry.get("local_relative_path")
        if not rel_path:
            results[key] = {
                "status": entry.get("download_result", {}).get("status", "not_downloaded"),
                "verified": False,
                "note": entry.get("download_result", {}).get("note", "No local file present."),
            }
            continue

        file_path = ROOT / rel_path
        if not file_path.exists():
            results[key] = {"status": "missing_file", "verified": False, "path": rel_path}
            continue

        actual_size = file_path.stat().st_size
        expected_size = entry.get("file_size_bytes")
        hashes = compute_hashes(file_path)
        manifest_hashes = entry.get("checksums", {})

        size_ok = expected_size is None or actual_size == expected_size
        sha_ok = not manifest_hashes.get("sha256") or hashes["sha256"] == manifest_hashes["sha256"]
        md5_ok = not manifest_hashes.get("md5") or hashes["md5"] == manifest_hashes["md5"]

        mirror_md5 = entry.get("expected_mirror_md5")
        mirror_md5_ok = True if not mirror_md5 else hashes["md5"] == mirror_md5

        archive_check: dict[str, Any] = {}
        archive_ok = True
        if file_path.suffix.lower() == ".zip":
            archive_check = verify_zip(file_path)
            archive_ok = archive_check["crc_test_passed"]
        elif file_path.suffix.lower() == ".7z":
            archive_check = verify_7z_header(file_path)
            archive_ok = archive_check["magic_valid"]

        verified = all([size_ok, sha_ok, md5_ok, mirror_md5_ok, archive_ok])
        results[key] = {
            "status": "verified" if verified else "verification_failed",
            "verified": verified,
            "path": rel_path,
            "file_size_bytes": actual_size,
            "size_matches_manifest": size_ok,
            "sha256": hashes["sha256"],
            "sha256_matches_manifest": sha_ok,
            "md5": hashes["md5"],
            "md5_matches_manifest": md5_ok,
            "md5_matches_upstream_mirror": mirror_md5_ok if mirror_md5 else None,
            "archive_check": archive_check,
        }
        print(f"[{results[key]['status'].upper()}] {key}: {actual_size:,} bytes | sha256={hashes['sha256'][:16]}...")

    report = {
        "schema_version": "1.0",
        "verified_at_utc": datetime.now(timezone.utc).isoformat(),
        "policy": "REAL_WORLD_PUBLIC_DATA_ONLY",
        "results": results,
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"[DONE] Wrote verification report: {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

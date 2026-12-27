"""Stage 2 dataset acquisition, provenance, and authenticity verification tests."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "datasets" / "raw"
MANIFEST_PATH = RAW_DIR / "dataset_manifest.json"
REPORT_PATH = RAW_DIR / "verification_report.json"


def test_manifest_exists_and_enforces_real_data_policy() -> None:
    assert MANIFEST_PATH.is_file(), "dataset_manifest.json is missing"
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest.get("policy") == "REAL_WORLD_PUBLIC_DATA_ONLY"
    assert "datasets" in manifest and len(manifest["datasets"]) >= 2


def test_verification_report_matches_manifest() -> None:
    assert REPORT_PATH.is_file(), "verification_report.json is missing"
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))

    assert report.get("policy") == "REAL_WORLD_PUBLIC_DATA_ONLY"
    results = report.get("results", {})

    # NASA IMS must be verified from official source
    nasa = results.get("nasa_ims")
    assert nasa is not None, "nasa_ims missing from verification report"
    assert nasa["verified"] is True, f"nasa_ims failed verification: {nasa}"
    assert nasa["size_matches_manifest"] is True
    assert nasa["sha256_matches_manifest"] is True
    assert nasa["archive_check"]["crc_test_passed"] is True

    # FEMTO-ST / PRONOSTIA must be verified with upstream MD5 match
    femto = results.get("femto_pronostia")
    assert femto is not None, "femto_pronostia missing from verification report"
    assert femto["verified"] is True, f"femto_pronostia failed verification: {femto}"
    assert femto["md5_matches_upstream_mirror"] is True
    assert femto["archive_check"]["magic_valid"] is True

    # Unavailable upstream datasets must be documented honestly (not faked)
    pb = manifest["datasets"].get("paderborn_kat")
    if pb and not results.get("paderborn_kat", {}).get("verified", False):
        assert pb["download_result"]["status"] != "downloaded"
        assert "no replacement" in pb["download_result"].get("note", "").lower()


def test_raw_files_have_official_or_verifiable_provenance() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    for key, entry in manifest["datasets"].items():
        assert entry.get("citation"), f"{key} missing citation"
        assert entry.get("license_note"), f"{key} missing license_note"
        assert entry.get("limitations"), f"{key} missing documented limitations"
        assert entry.get("environment_type"), f"{key} missing environment_type"
        if entry.get("local_relative_path"):
            p = ROOT / entry["local_relative_path"]
            assert p.is_file(), f"Missing verified raw file for {key}: {p}"
            assert p.stat().st_size == entry["file_size_bytes"]
            assert entry.get("checksums", {}).get("sha256")


def test_no_unexpected_synthetic_files_in_raw_or_processed() -> None:
    """Only manifest/report JSONs, README, .gitkeep, and verified dataset subdirs may exist."""
    allowed_raw_top = {"README.md", ".gitkeep", "dataset_manifest.json", "verification_report.json", "nasa_ims", "femto_pronostia", "paderborn_kat"}
    actual_raw_top = {p.name for p in RAW_DIR.iterdir()}
    unexpected_raw = actual_raw_top - allowed_raw_top
    assert not unexpected_raw, f"Unexpected entries in datasets/raw: {sorted(unexpected_raw)}"

    processed_entries = {p.name for p in (ROOT / "datasets" / "processed").iterdir()}
    assert processed_entries <= {"README.md", ".gitkeep"}, (
        f"Stage 2 must not populate processed datasets yet: {sorted(processed_entries)}"
    )


def test_stage2_documentation_exists_and_documents_limitations() -> None:
    doc = ROOT / "documentation" / "DATASET_DOCUMENTATION.md"
    assert doc.is_file(), "DATASET_DOCUMENTATION.md is missing"
    text = doc.read_text(encoding="utf-8")
    for expected in (
        "6cb42c263b0281c725abf99f4b9fcf49915c949f31dbd2333877dc2e06ce9ec2",
        "bc1f94f1c6be497653eb5a43e8a41f0f",
        "Laboratory run-to-failure",
        "6,324",
        "HTTP 503",
        "pickle.load()",
    ):
        assert expected in text, f"Expected provenance detail missing from docs: {expected}"

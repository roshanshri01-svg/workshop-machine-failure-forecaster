"""Strict request, pagination, and CSV upload validation utilities.

Enforces upload size limits, .csv extension checks, safe numeric parsing,
and non-destructive validation (never writes unverified or fake rows to SQLite).
"""

from __future__ import annotations

import csv
import io
import math
from pathlib import Path
from typing import Any

MAX_UPLOAD_ROWS = 50_000
MAX_PAGE_SIZE = 200
REQUIRED_OR_RECOGNIZED_COLS = frozenset({
    "timestamp",
    "measured_at",
    "rms",
    "rms_value",
    "acceleration",
    "ch1",
    "channel_1",
    "kurtosis",
    "std",
    "peak_abs",
})


def parse_positive_int(raw: str | None, default: int, minimum: int = 1, maximum: int = MAX_PAGE_SIZE) -> int:
    if raw is None or raw == "":
        return default
    try:
        val = int(raw)
    except ValueError as exc:
        raise ValueError(f"Expected integer parameter, got '{raw}'.") from exc
    if val < minimum or val > maximum:
        raise ValueError(f"Parameter must be between {minimum} and {maximum}.")
    return val


def validate_csv_upload(filename: str | None, raw_bytes: bytes, max_bytes: int) -> dict[str, Any]:
    """Validate an uploaded CSV strictly without modifying the database."""
    if not filename:
        raise ValueError("Uploaded file must include a filename.")
    if Path(filename).suffix.lower() != ".csv":
        raise ValueError("Only .csv files are accepted.")
    if len(raw_bytes) == 0:
        raise ValueError("Uploaded CSV file is empty.")
    if len(raw_bytes) > max_bytes:
        raise ValueError(f"Uploaded file exceeds maximum limit of {max_bytes // (1024 * 1024)} MB.")

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV file must be valid UTF-8 text.") from exc

    reader = csv.reader(io.StringIO(text))
    try:
        headers = [h.strip() for h in next(reader)]
    except StopIteration as exc:
        raise ValueError("CSV file contains no header row.") from exc

    if not headers or all(h == "" for h in headers):
        raise ValueError("CSV header row is empty.")

    lower_headers = [h.lower() for h in headers]
    if len(set(lower_headers)) != len(lower_headers):
        raise ValueError("CSV header contains duplicate column names.")

    matched_schema = sorted(set(lower_headers) & REQUIRED_OR_RECOGNIZED_COLS)
    if not matched_schema:
        raise ValueError(
            "CSV does not match expected bearing-measurement schema. "
            "Include at least one recognized column (e.g., rms, acceleration, ch1, timestamp, kurtosis)."
        )

    row_count = 0
    malformed_rows = 0
    null_cells = 0
    numeric_cells = 0

    for row in reader:
        if not row or all(cell.strip() == "" for cell in row):
            continue
        row_count += 1
        if row_count > MAX_UPLOAD_ROWS:
            raise ValueError(f"CSV exceeds maximum allowed row count ({MAX_UPLOAD_ROWS:,}).")
        if len(row) != len(headers):
            malformed_rows += 1
            continue
        for cell in row:
            tok = cell.strip()
            if tok == "" or tok.lower() in ("nan", "null", "na", "none"):
                null_cells += 1
                continue
            try:
                v = float(tok)
                if math.isfinite(v):
                    numeric_cells += 1
                else:
                    null_cells += 1
            except ValueError:
                pass

    if row_count == 0:
        raise ValueError("CSV contains headers only (zero data rows).")

    return {
        "valid": True,
        "filename": Path(filename).name,
        "size_bytes": len(raw_bytes),
        "columns": headers,
        "matched_schema_columns": matched_schema,
        "row_count": row_count,
        "malformed_rows": malformed_rows,
        "numeric_cells": numeric_cells,
        "null_or_missing_cells": null_cells,
        "persisted_to_database": False,
        "note": (
            "Schema validation succeeded. Upload was NOT inserted into the verified NASA IMS "
            "production database to preserve dataset separation and provenance integrity."
        ),
    }

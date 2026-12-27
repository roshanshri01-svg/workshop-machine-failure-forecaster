"""Vercel Python Serverless Function entrypoint for Workshop Machine Failure Forecaster.

Serves the existing Flask REST API and Stage 6 static frontend without modifying
local development (python backend/run.py) or approved Stage 5 model artifacts.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app

app = create_app(os.getenv("FLASK_ENV", "production"))

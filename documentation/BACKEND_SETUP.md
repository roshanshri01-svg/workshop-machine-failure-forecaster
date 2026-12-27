# Backend Setup Guide — Workshop Machine Failure Forecaster

## Requirements
- Python 3.12+
- Verified SQLite database at `database/workshop_forecaster.db` (Stage 3–5 populated)
- Saved Stage 5 Joblib artifacts in `models/`
- Dependencies from `requirements.txt` (Stage 7 installed `Flask-CORS 5.0.1` and `reportlab 4.5.1`)

## Local Startup
```powershell
python backend/run.py
```
Serves both:
- Frontend UI: `http://127.0.0.1:5000/`
- REST API: `http://127.0.0.1:5000/api/health` (and `/api/v1/health`)

## Architecture
- `backend/app/__init__.py` — Flask app factory `create_app()`, security headers (`nosniff`, `SAMEORIGIN`, CSP, `Referrer-Policy`), CORS, JSON error handlers, static serving of `frontend/`.
- `backend/app/config.py` — Environment-driven config (`DATABASE_URL`, `FLASK_ENV`, `SECRET_KEY`, `MAX_UPLOAD_MB`, `CORS_ALLOWED_ORIGINS`).
- `backend/app/api/routes.py` — REST Blueprint exposing `/api/*` and `/api/v1/*`.
- `backend/app/services/data_service.py` — Read-only SQLAlchemy queries.
- `backend/app/services/ml_service.py` — Read-only cached loader & inference wrapper for all 4 approved Stage 5 `.joblib` models.
- `backend/app/services/inspection_service.py` — Priority queue builder flagging `is_user_assumption = True`.
- `backend/app/services/report_service.py` — Real CSV and ReportLab PDF export builder.
- `backend/app/utils/validation.py` — Strict non-destructive CSV upload & integer pagination validator.

## Environment Variables (`.env.example`)
Copy `.env.example` to `.env` if overriding defaults (never commit `.env`):
- `FLASK_ENV`: `development` or `production`
- `DATABASE_URL`: `sqlite:///database/workshop_forecaster.db` (local) or PostgreSQL URL (Render production)
- `CORS_ALLOWED_ORIGINS`: comma-separated origins (restrict in production Stage 8!)
- `MAX_UPLOAD_MB`: `10`
- `PORT`: `5000` (local default; injected automatically by Render)

## Database Backup & Recovery
```powershell
Copy-Item database/workshop_forecaster.db "database/backups/workshop_forecaster_$(Get-Date -Format 'yyyyMMdd_HHmmss').db"
```
All dashboard, analytics, bearing, provenance, and prediction-run operations are strictly read-only against SQLite (`PRAGMA foreign_keys=ON;`).

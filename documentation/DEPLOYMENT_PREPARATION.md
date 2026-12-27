# Deployment Preparation Guide (For Stage 8 — Not Deployed Yet)

> **Status**: Application is **NOT** publicly deployed yet. Public hosting, domain, HTTPS, and live production verification belong strictly to **Stage 8**.

## Production Startup Command (`render.yaml`)
```bash
gunicorn --chdir backend "app:create_app('production')" --bind 0.0.0.0:$PORT
```
Health check path: `/api/health`

## Pre-Deployment Checklist (Stage 8)
- [ ] Initialize Git repository and push to GitHub (confirm `.env`, `*.db`, and large `datasets/raw/*` archives are ignored by `.gitignore`).
- [ ] Provision managed PostgreSQL database on Render and set `DATABASE_URL`.
- [ ] Configure `SECRET_KEY` (auto-generated via Render), `FLASK_ENV=production`, and **restrict `CORS_ALLOWED_ORIGINS`** to the production domain.
- [ ] Migrate verified authentic NASA IMS records into PostgreSQL and verify counts (`9,464 / 46,480 / 46,480 / 4 / 16 / 12`) + `PRAGMA`/FK checks.
- [ ] Confirm Stage 5 `.joblib` artifacts (~12.5 MB total) and `models/*.json` are committed or mounted on Render.
- [ ] Verify HTTPS, CSP headers, `/api/health`, live prediction execution, CSV upload rejection of invalid files, and PDF/CSV downloads on the public URL.

## Security Checklist
- [x] Zero mandatory login for read/forecast/report public access (no admin/destructive public endpoints exposed).
- [x] Parameterized SQLAlchemy queries only (no raw string SQL interpolation).
- [x] `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy`, `Content-Security-Policy`.
- [x] Centralized JSON error handlers (zero stack traces or internal file paths exposed).
- [x] Non-destructive CSV upload validation (`.csv` only, ≤10 MB, ≤50,000 rows).
- [x] Zero credentials or API secrets in frontend or source code.
- [ ] Restrict `CORS_ALLOWED_ORIGINS` from `*` to exact public URL during Stage 8 deployment.

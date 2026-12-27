# Stage 8 Deployment Report — Vercel + Neon PostgreSQL

> **Status:** LIVE & VERIFIED IN PRODUCTION
> **Platform:** Vercel (Python 3.12 Serverless Function, native Flask preset) + Neon PostgreSQL (`production`)
> **Public Production URL:** https://workshop-machine-failure-forecaster-six.vercel.app
> **Vercel Project:** `roshanshri01-9228/workshop-machine-failure-forecaster` (`prj_puF2buXeNSSQKCwhOWLAAYVTp4fK`)
> **Active Production Deployment:** `dpl_CxwRzXJS6XaCUd5ddsWkStvUvUj6` (`READY`, region `iad1`)
> **Neon Project:** `workshop-machine-failure-forecaster` (`noisy-hat-16204708`, org `org-fragrant-union-70340151`)
> **Neon Branch:** `production` (`br-lingering-flower-bsb9wr94`)
> **Verified Date (UTC):** 2026-12-27

---

## 1. Live Production Verification Summary

All checks were executed directly against **`https://workshop-machine-failure-forecaster-six.vercel.app`** with zero authentication or login required:

| Check | Result |
| :--- | :--- |
| `GET /api/health` | `200 OK` (`database: connected`, `data_policy: REAL_WORLD_PUBLIC_DATA_ONLY`) |
| `GET /api/analytics/overview` | `200 OK` (`9,464` snapshots, `46,480` channel records, `46,480` features, `12` bearings, `4` model versions, `16` experiments, `12` predictions, `10` high/critical alerts) |
| `GET /api/v1/models` | `200 OK` (`baseline_rule_v1`, `isolation_forest_v1`, `random_forest_cls_v1`, `random_forest_rul_v1`) |
| `GET /api/v1/experiments` | `200 OK` (`16` records) |
| `GET /api/predictions` | `200 OK` (`12` records) |
| `POST /api/predictions/run` (`IMS-S3-B3`, `baseline_rule_v1`) | `200 OK` (`high`, `is_anomaly=True`) |
| `POST /api/predictions/run` (`IMS-S3-B3`, `isolation_forest_v1`) | `200 OK` (`moderate`, `is_anomaly=True`) |
| `POST /api/predictions/run` (`IMS-S3-B3`, `random_forest_cls_v1`) | `200 OK` (`critical`, `risk_score=0.9444`, `rul=1.6 h`) |
| `POST /api/predictions/run` (`IMS-S3-B3`, `random_forest_rul_v1`) | `200 OK` (`high`, `rul=1.6 h`) |
| `POST /api/inspections/plan` | `200 OK` (`queue_len=12`, user assumptions clearly tagged) |
| `GET /api/reports/export?format=csv&scope=overview` | `200 OK` (`3,402 B`) |
| `GET /api/reports/export?format=pdf&scope=overview` | `200 OK` (`3,391 B`, `application/pdf`) |
| `GET /api/analytics/trends?run_code=IMS_SET_3&metric=rms` | `200 OK` (`18,422 B`) |
| All 7 frontend pages (`/`, `/pages/{dashboard,datasets,predict,analytics,inspections,reports}.html`) | `200 OK` (all 7 verified) |
| Invalid file upload (`bad.txt`) | `400 Bad Request` (`"Only .csv files are accepted."`) |

### Security Headers & CORS Isolation (Verified Live)
- `Strict-Transport-Security`: `max-age=31536000; includeSubDomains`
- `Content-Security-Policy`: `default-src 'self'; script-src 'self' https://cdn.jsdelivr.net; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self';`
- `X-Content-Type-Options`: `nosniff`
- `X-Frame-Options`: `SAMEORIGIN`
- `Referrer-Policy`: `strict-origin-when-cross-origin`
- `Access-Control-Allow-Origin` for trusted production origin: echoed (`https://workshop-machine-failure-forecaster-six.vercel.app`)
- `Access-Control-Allow-Origin` for untrusted origin (`https://evil.example.com`): `None` (rejected)

### Browser UI Verification (Host-Verified Origin)
Verified live at `https://workshop-machine-failure-forecaster-six.vercel.app` with **zero login walls**, **zero console errors**, and **zero failed network requests**:
- **Landing (`/`)**: Baseline stats (`9,464` files, `46,480` rows, `951,910,400` readings, `0` synthetic records), Dataset Registry, 4 Stage 5 models.
- **Dashboard (`/pages/dashboard.html`)**: `API Connected`, KPI cards (`9,464` / `46,480` / `12` / `10`), `RMS Degradation Trends` Chart.js canvas, 12 bearing prediction rows.
- **AI Prediction (`/pages/predict.html`)**: Live `IMS-S3-B3` + `random_forest_cls_v1` inference → **`Critical` / `0.9444`**, source snapshot `4th_test/txt/2004.04.18.02.32.55`, SHA-256 provenance prefix `34489f7df58c2a85…`, feature contributions chart, Stage 5 limitations panel.
- **Analytics (`/pages/analytics.html`)**: All 16 experiment rows, pooled LOTRO bar chart, confusion matrix (`43,457` TN / `641` FP / `1,286` FN / `1,084` TP), `IMS_SET_3` RMS trend chart, RUL extrapolation disclosure.

---

## 2. Database Migration Verification (SQLite → Neon PostgreSQL)

Executed via `database/scripts/migrate_sqlite_to_postgres.py` against Neon branch `production` (`br-lingering-flower-bsb9wr94`) using `DATABASE_URL_UNPOOLED` (duration `1m35s`, single transactional run):

| Table | Source (SQLite) | Target (Neon PG) |
| :--- | ---: | ---: |
| `datasets` | 3 | 3 |
| `test_runs` | 3 | 3 |
| `machines` | 12 | 12 |
| `raw_snapshots` | 9,464 | 9,464 |
| `sensor_measurements` | 46,480 | 46,480 |
| `raw_waveform_samples` | 0 | 0 |
| `extracted_features` | 46,480 | 46,480 |
| `model_versions` | 4 | 4 |
| `experiments` | 16 | 16 |
| `predictions` | 12 | 12 |
| `inspection_recommendations` | 0 | 0 |
| `ingestion_logs` | 1 | 1 |
| **Total** | **102,475** | **102,475** |

Verified live PostgreSQL `CHECK` constraints in `pg_constraint`:
- `ck_datasets_no_synthetic`: `CHECK ((NOT is_synthetic))`
- `ck_datasets_origin_authentic`: `CHECK (data_origin IN ('authentic_public_dataset', 'validated_user_upload'))`
- `ck_datasets_status_valid`: `CHECK (status IN ('active', 'registered_pending_upstream', 'hold_security_review', 'archived'))`

---

## 3. Environment Variables Configured (Production — No Values Recorded)

| Variable | Type | Purpose |
| :--- | :--- | :--- |
| `DATABASE_URL` | Secret (Hidden) | Pooled Neon PostgreSQL connection string (`production`) |
| `SECRET_KEY` | Secret (Hidden) | Randomly generated Flask secret key |
| `FLASK_ENV` | Config | `production` |
| `MAX_UPLOAD_MB` | Config | `4` (aligned with Vercel's 4.5 MB request body limit) |
| `CORS_ALLOWED_ORIGINS` | Config | `https://workshop-machine-failure-forecaster-six.vercel.app` |

---

## 4. Issues Diagnosed & Fixed During Deployment

1. **PostgreSQL boolean `CHECK` constraint (`backend/app/models.py`)**: Changed `is_synthetic = 0` → `NOT is_synthetic` (valid on both SQLite and PostgreSQL).
2. **Vercel `uv` Python patch mismatch (`.python-version`)**: Changed `3.12.10` → `3.12` because Vercel's runtime sets `UV_PYTHON_DOWNLOADS=never` and ships its own `3.12.x` patch.
3. **SQLAlchemy 2.1 default Postgres driver (`backend/app/config.py`, `database/scripts/migrate_sqlite_to_postgres.py`)**: Normalized `postgresql://` → `postgresql+psycopg2://` so SQLAlchemy uses the installed `psycopg2-binary` driver instead of attempting to import missing `psycopg` v3.
4. **Native Flask routing rewrite (`vercel.json`)**: Removed the redundant `/(.*) -> /api/index` rewrite because Vercel's native Flask preset already routes to `api/index.py` with the original `PATH_INFO` (the rewrite had overwritten `PATH_INFO` to `/api/index`, causing 404s).

---

## 5. Preserved Data & Artifacts Integrity

- **Local raw archive (`datasets/raw/nasa_ims/IMS.zip`)**: Untouched, SHA-256 `6cb42c263b0281c725abf99f4b9fcf49915c949f31dbd2333877dc2e06ce9ec2` (verified match).
- **Local SQLite database (`database/workshop_forecaster.db`)**: Untouched.
- **Stage 5 `.joblib` model artifacts (`models/`)**: Untouched (`12,537,766 B` / `11.96 MB`).
- **Stage 8 readiness tests (`tests/test_stage8_readiness.py`)**: `7/7 passed in 1.30s`.
- **Unused legacy Render config (`render.yaml`)**: Left in repository harmlessly for reference; production runs on Vercel + Neon.

---

## 6. Known Limitations (Transparent Disclosure)

1. **Vercel 4.5 MB payload cap**: Serverless requests/responses are capped at `4.5 MB` (`413 FUNCTION_PAYLOAD_TOO_LARGE`). Production sets `MAX_UPLOAD_MB=4` so uploads > 4 MB are rejected cleanly with JSON (all exports/API responses are `< 20 KB`).
2. **Stage 5 / NASA IMS limitations** (displayed in UI, API, and exported reports):
   - Laboratory endurance rig at constant `2,000 RPM`, `6,000 lbs` radial load, vibration only (`temperature_c` and `motor_current_a` are `NULL`).
   - Only `4` documented failed bearings across `3` run-to-failure sessions (`IMS-S1-B3`, `IMS-S1-B4`, `IMS-S2-B1`, `IMS-S3-B3`).
   - Tree-based RUL (`random_forest_rul_v1`) saturates at its training ceiling (`341.27 h` on `IMS_SET_3`, `MAE 291.97 h`) and is unvalidated on the `8` non-failed sibling bearings.
   - Shared-shaft mechanical coupling triggers elevated risk alerts on adjacent non-failed bearings at end of test.
   - Unseen-session recall on `random_forest_cls_v1` is low (`IMS_SET_2: 0.2297`, `IMS_SET_3: 0.1400`), though precision (`0.6284`) and false alarms/day (`0.82`) are strong.
   - Proxy failure label (final 15% active runtime on documented failed bearings) is used for classification evaluation only.
3. **Minor UI note**: On the Analytics page, the table header reads *"All 16 SQLite Experiment Evaluation Records"* even when served from Neon PostgreSQL (purely cosmetic text label from Stage 6; data is authentic Neon PostgreSQL).
4. **Neon MCP API key hygiene**: `neon init` minted an account-wide MCP key (ID `3687145`, stored only in `C:\Users\USER\.gemini\config\mcp_config.json`, not in the repo). It can be revoked anytime via `neon api-keys revoke 3687145`.

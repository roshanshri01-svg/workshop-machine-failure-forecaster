# Frontend Integration Guide

## How Stage 6 Frontend Connects to Stage 7 Backend
Flask serves `frontend/` directly from the same origin (`http://127.0.0.1:5000`), so `/api/*` requests require zero cross-origin workarounds locally or on Render.

| Page | Live Endpoints Connected | Behavior When Backend Offline |
| --- | --- | --- |
| `index.html` | Static verified baseline summary | Renders verified repository facts |
| `pages/dashboard.html` | `/api/analytics/overview`, `/api/predictions`, `/api/analytics/trends?metric=rms` | Honest empty states (`—` KPIs, zero mock charts) |
| `pages/datasets.html` | `/api/datasets`, `/api/measurements?run_code=&search=`, `POST /api/datasets/upload` | Honest empty tables + client-side CSV pre-validation |
| `pages/predict.html` | `/api/machines`, `POST /api/predictions/run` | Honest empty result panel + limitation callout |
| `pages/analytics.html` | `/api/analytics/models`, `/api/analytics/trends?run_code=IMS_SET_3&metric=rms` | Honest empty states (zero fake counts) |
| `pages/inspections.html` | `POST /api/inspections/plan` | Honest offline callout; never fabricates history |
| `pages/reports.html` | `/api/health`, `/api/reports/export?format=pdf|csv&scope=...` | Honest warning; no placeholder downloads |

## Data-Lineage Badges in UI
- `MEASURED`: Direct NASA IMS sensor readings (`temperature_c`/`motor_current_a` explicitly shown as `Unavailable (NULL)`).
- `CALCULATED`: Stage 4 derived time-domain/FFT features.
- `PREDICTION`: Approved Stage 5 model outputs (`anomaly_score` clearly distinguished from failure probability; RUL explicitly marked indicative / unvalidated on siblings).
- `USER ASSUMPTION`: Technician count, inspection duration, and shift hours entered in Smart Inspection Planner.

## Security Measures
- `WMFF_UI.escapeHtml()` applied to all dynamic text injected into HTML.
- Strict Content-Security-Policy header (`default-src 'self'`, allowing only Chart.js CDN and Google Fonts).
- Zero secrets or DB credentials anywhere in `frontend/`.

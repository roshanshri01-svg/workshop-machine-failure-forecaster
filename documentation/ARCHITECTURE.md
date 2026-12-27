# Workshop Machine Failure Forecaster — System Architecture

## 1. Purpose
**Workshop Machine Failure Forecaster** is a public, zero-login web application for analyzing real-world rotating machinery degradation and predicting bearing failure risk using verifiable public industrial datasets and traceable Machine Learning models.

## 2. Architectural Principles
1. **Real-World Data Only**: Zero synthetic, fabricated, simulated, or placeholder measurements anywhere in the database, API responses, charts, or UI.
2. **Strict Separation of Layers**:
   - Raw original dataset files live immutably in `datasets/raw/`.
   - Cleaned/feature-engineered outputs live in `datasets/processed/` with recorded preprocessing versions.
   - Database persists metadata, provenance, original measurements, extracted features, model versions, predictions, evaluation records, and inspection recommendations.
   - Backend Flask REST API exposes validated, read-safe endpoints and schema-checked CSV uploads.
   - Frontend is a responsive HTML5/CSS3/JS + Chart.js industrial analytics interface with no hidden mock fallbacks.
3. **Traceability**: Every displayed measurement, calculated feature, and prediction links back to its `dataset_id`, source URL, original file/run identifier, preprocessing version, or `model_version_id`.
4. **Leakage-Free ML**: Time-ordered splits by bearing/run lifecycle prevent future-to-past or cross-window leakage.
5. **Security & Public Access**: No mandatory login; strict input validation, CSV schema enforcement, upload size limits, safe error messages, and environment-managed secrets.

## 3. High-Level Component Diagram

```mermaid
flowchart LR
    subgraph Sources["Authentic Public Sources"]
        NASA["NASA IMS Bearing Dataset"]
        FEMTO["FEMTO-ST / PRONOSTIA"]
        PU["Paderborn University Bearing"]
    end

    subgraph DataLayer["Data Storage"]
        RAW["datasets/raw/\n(Immutable originals + checksums)"]
        PROC["datasets/processed/\n(Cleaned + extracted features)"]
        DB["Relational Database\nSQLite (local) / PostgreSQL (prod)"]
    end

    subgraph ML["ML Pipeline (backend/app/ml & notebooks/)"]
        FEAT["Feature Extraction\n(Pandas / NumPy)"]
        TRAIN["Models: Baseline, RF,\nIsolation Forest, RUL"]
        ART["models/\n(Joblib artifacts + metadata)"]
    end

    subgraph Web["Web Application"]
        API["Flask REST API\n(backend/app/)"]
        UI["Static Industrial UI\n(frontend/ + Chart.js)"]
        REP["Report Generator\n(CSV / PDF -> reports/)"]
    end

    Sources --> RAW
    RAW --> FEAT
    FEAT --> PROC
    RAW --> DB
    PROC --> DB
    PROC --> TRAIN
    TRAIN --> ART
    TRAIN --> DB
    ART --> API
    DB --> API
    API --> REP
    UI <--> API
```

## 4. Planned Directory Responsibilities

| Directory | Responsibility |
| --- | --- |
| `frontend/` | HTML5 pages (`pages/`), CSS design system (`assets/css/`), vanilla JS API clients & Chart.js visualizations (`assets/js/`), static assets (`assets/images/`). |
| `backend/` | Flask application factory, configuration (`app/config.py`), REST blueprints (`app/api/`), business logic (`app/services/`), ML inference & feature pipelines (`app/ml/`), validation/security utilities (`app/utils/`). |
| `database/` | Relational schema definitions, SQL migrations (`migrations/`), and authentic ingestion/integrity scripts (`scripts/`). |
| `datasets/raw/` | Unmodified downloaded public dataset files and SHA-256 verification manifests. Never edited in place. |
| `datasets/processed/` | Reproducible outputs from documented cleaning and feature-extraction pipelines. |
| `models/` | Serialized Scikit-learn/Joblib model artifacts and JSON model cards with training/evaluation metadata. |
| `notebooks/` | Reproducible exploratory data analysis (EDA) and modeling notebooks. |
| `reports/` | Generated report templates and runtime export directory (`exports/`). |
| `tests/` | Automated pytest suite covering structure, data provenance, anti-synthetic guards, DB integrity, upload validation, ML leakage prevention, API, and UI checks. |
| `documentation/` | Architecture, data provenance policy, API contract, and model/deployment documentation. |

## 5. Planned Relational Database Entities (Stage 3)
1. `datasets` — dataset name, version, official source URL, license, collection protocol, sampling rate, units, damage type classification, checksum manifest.
2. `machines` — machine/bearing identifiers linked to `datasets`, test rig metadata, channel orientation, run label.
3. `sensor_measurements` — original raw readings or run-level raw samples, measurement sequence, timestamp (NULL where unavailable in source), units, provenance file reference.
4. `extracted_features` — calculated statistical/frequency-domain features linked to measurement window and preprocessing version.
5. `model_versions` — algorithm name, hyperparameters, dataset version, split strategy, artifact path, training timestamp, limitations.
6. `experiments` — evaluation run records with precision, recall, F1, confusion matrix, false alarms/day, lead time, MAE/RMSE (NULL where unsupported).
7. `predictions` — inference output linked to `model_versions` and machine/window, anomaly score, failure risk level, predicted RUL (NULL if unsupported), contributing features JSON.
8. `inspection_recommendations` — derived priority guidance linked to validated predictions, explicitly separating model risk signals from user-entered scheduling assumptions.

## 6. API Surface Plan (Stage 7)
- `GET /api/health` — service status and DB connectivity (no secrets exposed).
- `GET /api/datasets` & `GET /api/datasets/<id>` — metadata, provenance, license, record counts.
- `GET /api/machines` & `GET /api/machines/<id>/measurements` — paginated original measurements & filters.
- `GET /api/machines/<id>/features` — calculated statistical features.
- `POST /api/datasets/upload` — schema-validated CSV upload with size/type limits.
- `POST /api/predictions/run` — execute supported ML model on a verified machine run.
- `GET /api/predictions` — stored prediction history with provenance.
- `GET /api/analytics/overview`, `/api/analytics/models`, `/api/analytics/trends` — chart-ready authentic metrics.
- `POST /api/inspections/plan` — prioritize inspections using user-supplied technician availability/duration assumptions.
- `GET /api/reports/export` — downloadable CSV/PDF report including dataset source, model version, evaluation stats, and limitations.

## 7. Technology Stack
- **Frontend**: HTML5, CSS3, JavaScript (ES6+), Chart.js
- **Backend**: Python 3.12, Flask, Flask-CORS, Gunicorn
- **Database**: SQLite (local dev), PostgreSQL (production via `DATABASE_URL`)
- **ML**: Pandas, NumPy, Scikit-learn, Joblib
- **Reports**: ReportLab (PDF), standard CSV streaming
- **Deployment**: GitHub + Render (`render.yaml`)

## 8. Security Posture
- Environment variables via `.env` (gitignored); template provided in `.env.example`.
- Maximum upload size enforced (`MAX_CONTENT_LENGTH`, default 10 MB).
- Strict CSV extension, MIME, header schema, numeric parsing, and row count validation.
- Parameterized ORM/SQL queries only.
- Generic client-facing error payloads (no tracebacks, credentials, or internal file paths).
- Read-safe public endpoints without mandatory user accounts.

## 9. Staged Delivery Plan
- **Stage 1**: Project architecture and folder structure *(current)*
- **Stage 2**: Dataset acquisition and authenticity verification
- **Stage 3**: Database design and authentic data ingestion
- **Stage 4**: Data cleaning, preprocessing and exploratory analysis
- **Stage 5**: Machine learning model development and evaluation
- **Stage 6**: Professional UI/UX implementation
- **Stage 7**: Backend and frontend integration
- **Stage 8**: Complete testing and validation
- **Stage 9**: GitHub integration and public deployment

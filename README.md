# Workshop Machine Failure Forecaster

A public industrial analytics web application for bearing degradation analysis, anomaly detection, failure risk forecasting, and inspection planning — built exclusively on **authentic, verifiable real-world industrial datasets**.

> **Zero Synthetic Data Policy**: This repository strictly prohibits synthetic, fabricated, simulated, or dummy machine measurements, failure events, maintenance histories, or model metrics. See [DATA_PROVENANCE_POLICY.md](documentation/DATA_PROVENANCE_POLICY.md).

## Target Authentic Public Datasets
1. **NASA IMS Bearing Dataset** — https://data.nasa.gov/
2. **FEMTO-ST / PRONOSTIA Bearing Dataset** — https://www.femto-st.fr/
3. **Paderborn University Bearing Dataset** — https://mb.uni-paderborn.de/en/kat/research/bearing-datacenter

## Technology Stack
- **Frontend**: HTML5, CSS3, JavaScript, Chart.js
- **Backend**: Python 3.12, Flask REST API
- **Database**: SQLite (local development) / PostgreSQL (production)
- **Machine Learning**: Pandas, NumPy, Scikit-learn, Joblib
- **Deployment**: GitHub + Render

## Project Structure
```text
├── frontend/             # Industrial UI (HTML5, CSS3, JS, Chart.js)
├── backend/              # Flask REST API, services, ML inference, validation
├── database/             # Schema, migrations, authentic ingestion scripts
├── datasets/
│   ├── raw/              # Immutable downloaded original public datasets
│   └── processed/        # Reproducible cleaned/feature-extracted outputs
├── models/               # Serialized ML models and metadata cards
├── notebooks/            # Reproducible EDA and modeling notebooks
├── reports/              # Export templates and runtime exports/
├── tests/                # Automated verification & anti-synthetic guards
└── documentation/        # Architecture, provenance policy, guides
```

## Development Stages
- [x] **Stage 1**: Project architecture and folder structure
- [ ] **Stage 2**: Dataset acquisition and authenticity verification
- [ ] **Stage 3**: Database design and authentic data ingestion
- [ ] **Stage 4**: Data cleaning, preprocessing and exploratory analysis
- [ ] **Stage 5**: Machine learning model development and evaluation
- [ ] **Stage 6**: Professional UI/UX implementation
- [ ] **Stage 7**: Backend and frontend integration
- [ ] **Stage 8**: Complete testing and validation
- [ ] **Stage 9**: GitHub integration and public deployment

## Architecture Documentation
See [ARCHITECTURE.md](documentation/ARCHITECTURE.md) for system design, data flow, planned database entities, API layout, and security posture.

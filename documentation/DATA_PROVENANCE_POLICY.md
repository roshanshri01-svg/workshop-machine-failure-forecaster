# Data Provenance & Zero-Synthetic-Data Policy

## Non-Negotiable Rule
**Workshop Machine Failure Forecaster** must NEVER contain synthetic, fabricated, simulated, dummy, or randomly generated machine measurements, failure events, maintenance histories, technician records, or evaluation scores.

## Approved Primary Public Sources
1. **NASA IMS Bearing Dataset**
   - Source: https://data.nasa.gov/ (also archived via NASA Prognostics Data Repository)
   - Type: Run-to-failure bearing vibration measurements (experimentally accelerated endurance tests).
2. **FEMTO-ST / PRONOSTIA Bearing Dataset (IEEE PHM 2012)**
   - Source: https://www.femto-st.fr/
   - Type: Run-to-failure bearing vibration & temperature under accelerated load conditions.
3. **Paderborn University Bearing Dataset (KAt DataCenter)**
   - Source: https://mb.uni-paderborn.de/en/kat/research/bearing-datacenter
   - Type: Healthy, artificially damaged, and real-damaged bearing vibration & motor current signals.

## Mandatory Metadata Recorded Per Dataset
- Dataset name & version
- Official source URL & download date (UTC)
- License & attribution terms
- Original file names and SHA-256 checksums
- Measurement units & sampling frequency
- Collection setup (load, RPM, sensor axis, run-to-failure vs steady-state)
- Damage classification (`healthy`, `naturally_damaged`, `experimentally_induced`, `artificially_damaged`)
- Preprocessing steps & version identifier

## Handling Missing Data & Limitations
- Never impute missing values by inventing numbers in raw tables.
- Preserve missing source values as `NULL` in the database and display them explicitly as unavailable in the UI.
- Do not merge incompatible datasets (different sampling rates, sensors, or failure definitions) without explicitly documenting the differences and keeping dataset boundaries intact.
- If a dataset cannot be downloaded due to availability or licensing gates, record the exact error and present an honest empty state — never substitute fabricated data.
- Clearly separate three distinct data categories in both API responses and UI:
  1. **Measured data** (raw source values)
  2. **Calculated features** (deterministic math applied to measured data)
  3. **Model predictions** (ML outputs with version, metrics, and limitations)

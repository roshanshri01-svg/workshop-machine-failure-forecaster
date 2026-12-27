# Dataset Acquisition, Authenticity & Limitations Documentation (Stage 2)

## Summary Status

| Dataset | Source Status | Local Raw Artifact | Size (bytes) | Integrity Verified | Primary Use Status |
| --- | --- | --- | ---: | --- | --- |
| **NASA IMS Bearing Dataset** | Official NASA Portal (`data.nasa.gov`) | `datasets/raw/nasa_ims/IMS.zip` | 1,061,902,801 | **YES** (SHA-256 + full ZIP CRC + nested RAR inspection + official PDF) | **READY for Stage 3 ingestion** |
| **FEMTO-ST / PRONOSTIA (IEEE PHM 2012)** | Original FEMTO-ST site discontinued; Figshare DOI mirror (`10.6084/m9.figshare.30595484.v1`) | `datasets/raw/femto_pronostia/IEEE_2012_PHM_Prognostic_Challenge_dataset.7z` | 195,550,299 | **YES (checksum & header)**; MD5 matches Figshare API | **HOLD — contains binary Python pickles (not raw CSVs)** |
| **Paderborn University (KAt DataCenter)** | Official docs online (200); file server HTTP **503** | None downloaded | 0 | N/A (upstream unavailable) | **UNAVAILABLE — no substitute created** |

Zero synthetic, simulated, random, dummy, or fabricated data files exist anywhere in this project.

---

## 1. NASA IMS Bearing Dataset (Primary Verified Dataset)

- **Official Landing Page**: https://data.nasa.gov/dataset/ims-bearings
- **Official Metadata API**: `https://data.nasa.gov/api/3/action/package_show?id=ims-bearings`
- **Official Direct Download URL**: https://data.nasa.gov/docs/legacy/IMS.zip (resolved to `data-nasa-bucket-production.s3.us-east-1.amazonaws.com`)
- **Downloaded At (UTC)**: `2026-12-27T10:03:57.351213+00:00`
- **Local Unmodified Archive**: `datasets/raw/nasa_ims/IMS.zip`
- **File Size**: `1,061,902,801` bytes (~1.01 GiB)
- **SHA-256**: `6cb42c263b0281c725abf99f4b9fcf49915c949f31dbd2333877dc2e06ce9ec2`
- **MD5**: `57b2e74587d73b5485fe0d55731e1331`
- **ZIP CRC Verification**: `testzip()` returned `None` (0 corrupted entries across all 10 ZIP members).
- **Extracted Read-Only Documentation**: `datasets/raw/nasa_ims/docs/Readme Document for IMS Bearing Data.pdf` (400,443 bytes, CRC `e26a2cc1`).
- **Maintainer / Organization (NASA API)**: Christopher Teubert / NASA (`metadata_modified`: `2025-05-29T20:34:16.613387`).
- **License**: NASA Open Data Portal lists `other-license-specified` (`license_url: null`). Dataset provided publicly for academic/research use with proper attribution.
- **Citation**:
  > Lee, J., Qiu, H., Yu, G., Lin, J., and Rexnord Technical Services (2007). *Bearing Data Set*. IMS, University of Cincinnati. NASA Ames Prognostics Data Repository.
  > Reference Paper (from embedded PDF): Hai Qiu, Jay Lee, Jing Lin. *"Wavelet Filter-based Weak Signature Detection Method and its Application on Roller Bearing Prognostics."* Journal of Sound and Vibration 289 (2006) 1066–1090.

### Verified Test Rig & Sensor Metadata (from Embedded Official PDF)
- **Environment Type**: **Laboratory run-to-failure endurance test rig** (NOT an in-service variable-duty factory machine).
- **Bearings**: 4 × Rexnord ZA-2115 double-row rolling element bearings on one shaft, force lubricated.
- **Operating Conditions**: Constant **2,000 RPM** AC motor (coupled via rub belts), constant **6,000 lbs** radial load via spring mechanism.
- **Sensors**: PCB 353B33 High Sensitivity Quartz ICP accelerometers on bearing housings; NI DAQ Card 6062E.
- **Sampling Rate**: **20 kHz**, **20,480 samples per snapshot** (documented by IMS as "1-second vibration signal snapshots"; note that `20,480 / 20,000 = 1.024 s` actual duration).
- **Damage Classification**: Experimentally accelerated **natural wear-to-failure** after exceeding rated life (>100 million revolutions).

### Nested Archive Verification (`datasets/raw/nasa_ims/archives/`)

| Test Set | Archive File | Archive Size (bytes) | Actual Data Files | Rows × Cols / File | Timestamp Span (from filenames) | Channel Mapping (PDF) | Documented End-of-Test Failure (PDF) |
| --- | --- | ---: | ---: | --- | --- | --- | --- |
| **Set 1** | `1st_test.rar` | 366,567,310 | **2,156** *(matches PDF)* | 20,480 × 8 | `2003.10.22.12.06.24` → `2003.11.25.23.39.56` | B1: Ch1–2, B2: Ch3–4, B3: Ch5–6, B4: Ch7–8 | Inner race defect (B3), roller element defect (B4) |
| **Set 2** | `2nd_test.rar` | 85,581,092 | **984** *(matches PDF)* | 20,480 × 4 | `2004.02.12.10.32.39` → `2004.02.19.06.22.39` | B1: Ch1, B2: Ch2, B3: Ch3, B4: Ch4 | Outer race failure (B1) |
| **Set 3** | `3rd_test.rar` | 609,047,134 | **6,324** *(PDF states 4,448)* | 20,480 × 4 | `2004.03.04.09.27.46` → `2004.04.18.02.32.55` *(PDF states Apr 4 19:01:57)* | B1: Ch1, B2: Ch2, B3: Ch3, B4: Ch4 | Outer race failure (B3) |

**Verified archival discrepancy**: `3rd_test.rar` stores files inside folder `4th_test/txt/` and actually contains **6,324** files extending through `2004.04.18.02.32.55`, whereas the PDF lists 4,448 files ending `2004.04.04 19:01:57`. This is a genuine archival discrepancy present in NASA's original `IMS.zip` and must be preserved/documented cleanly during Stage 3 ingestion and Stage 4 EDA.

### Explicit Limitations of NASA IMS Data
1. **Laboratory rig vs. field machinery**: Constant speed (2,000 RPM) and constant radial load (6,000 lbs); does not reflect variable loads, starts/stops, thermal transients, or contamination in real industrial workshops.
2. **Small number of independent failures**: Only 3 run-to-failure sessions (4 failed bearings documented out of 12 bearing positions). Generalization across diverse machine types is inherently limited.
3. **Vibration only**: Although Figure 1 in the PDF illustrates thermocouples, the released ASCII files contain accelerometer channels only — **no temperature, motor current, load, or maintenance history records** exist.
4. **Channel asymmetry**: Set 1 records 2 orthogonal axes per bearing (8 channels), whereas Sets 2 and 3 record 1 channel per bearing (4 channels). Models comparing across sets must account for this difference.
5. **Irregular wall-clock gaps**: Per the PDF, larger timestamp gaps correspond to pausing and resuming tests on subsequent working days. Models must not assume uniform 10-minute spacing everywhere without checking actual filename timestamps.
6. **Snapshot duration rounding**: Documented as "1-second snapshots," though `20,480` samples at `20 kHz` spans `1.024 s`.

---

## 2. FEMTO-ST / PRONOSTIA Bearing Dataset (IEEE PHM 2012 Data Challenge)

- **Original Official Source**: `https://www.femto-st.fr/en/Research-departments/AS2M/Research-groups/PHM/IEEE-PHM-2012-Data-challenge` *(no longer actively hosted)*
- **Verifiable Mirror Source**: Figshare DOI `10.6084/m9.figshare.30595484.v1` (`https://ndownloader.figshare.com/files/59486987`)
- **Downloaded At (UTC)**: `2026-12-27T10:44:42.889163+00:00`
- **Local Unmodified Archive**: `datasets/raw/femto_pronostia/IEEE_2012_PHM_Prognostic_Challenge_dataset.7z`
- **File Size**: `195,550,299` bytes (~186.5 MiB)
- **SHA-256**: `72f1e5fef9ce7fc0762d192df6aa7749c6a30fc2bedf6571998b1eaf3de4faaf`
- **MD5**: `bc1f94f1c6be497653eb5a43e8a41f0f` (**exact match** to Figshare API `computed_md5`)
- **7z Header Check**: Valid magic bytes `377abcaf271c`, format version `0.4`.
- **License**: Figshare mirror leaves `license` blank (`null`); original IEEE PHM 2012 challenge dataset released for academic research with citation.
- **Citation**:
  > Nectoux, P., Gouriveau, R., Medjaher, K., Ramasso, E., Chebel-Morello, B., Zerhouni, N., & Varnier, C. (2012). *PRONOSTIA: An experimental platform for bearings accelerated degradation tests.* IEEE ICPHM.

### Critical Format & Security Finding
Non-destructive archive listing revealed that this Figshare `.7z` mirror contains **two binary Python pickle files** (`training_dataset.txt`, `testing_dataset.txt`), **not** the original plain-text `acc_XXXXX.csv` / `temp_XXXXX.csv` files.
- **Security decision**: This project will **NOT** execute `pickle.load()` on third-party binary uploads because pickle deserialization can execute arbitrary code.
- **Options for Stage 3**:
  1. Proceed using **NASA IMS raw ASCII files** as the primary verified dataset (recommended for maximum official provenance & safety), keeping the Figshare `.7z` untouched as reference metadata.
  2. Optionally acquire the plain-text CSV PRONOSTIA mirror (`Learning_set/`, `Test_set/`, `Full_Test_Set/`, and `IEEEPHM2012-Challenge-Details.pdf`) from a public CSV repository if you explicitly approve using that mirror.

### Explicit Limitations of PRONOSTIA Data
- Laboratory accelerated degradation platform (not long-duration industrial shop-floor machines).
- Different sampling rate (`25.6 kHz`) and test bearing geometry vs. NASA IMS (`20 kHz`) — cannot be naively merged.
- Several test-set runs are truncated prior to failure (censored runs).
- Temperature files are missing for a subset of bearings (must remain `NULL`/unavailable).

---

## 3. Paderborn University Bearing Dataset (KAt DataCenter)

- **Official Landing Page**: https://mb.uni-paderborn.de/en/kat/research/bearing-datacenter (`HTTP 200 OK`)
- **Official File Server**: `https://groups.uni-paderborn.de/kat/BearingDataCenter/` (**`HTTP 503 Service Unavailable`** — *"Webangebot der Universität Paderborn temporär nicht erreichbar"*, checked `2026-12-27T10:44:48Z`)
- **License**: Creative Commons Attribution-NonCommercial 4.0 International (**CC BY-NC 4.0**).
- **Citation**:
  > Lessmeier, C., Kimotho, J. K., Zimmer, D., & Sextro, W. (2016). *Condition Monitoring of Bearing Damage in Electromechanical Drive Systems by Using Motor Current Signals of Electric Motors.* PHME16, Bilbao, Spain.
- **Status**: **Not downloaded.** Because the official file server is temporarily unavailable, no files were fetched from unofficial mirrors and zero replacement data was created. Can be added later if the university server returns online.

---

## 4. Machine-Readable Verification Files
- Manifest: [dataset_manifest.json](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/datasets/raw/dataset_manifest.json)
- Verification Report: [verification_report.json](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/datasets/raw/verification_report.json)
- Acquisition Script: [acquire_datasets.py](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/database/scripts/acquire_datasets.py)
- Integrity Verifier: [verify_raw_datasets.py](file:///c:/Users/USER/OneDrive/Desktop/mini%20pro/database/scripts/verify_raw_datasets.py)

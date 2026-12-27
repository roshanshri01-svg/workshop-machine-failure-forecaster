# Raw Datasets Directory

Store ONLY unmodified, original downloaded public dataset files in this directory (for example, NASA IMS, FEMTO-ST/PRONOSTIA, or Paderborn University Bearing files).

## Rules
- Do NOT edit files in this folder in place.
- Do NOT place synthetic, simulated, or sample/dummy CSVs here.
- Record SHA-256 checksums, source URLs, license terms, and acquisition timestamps in a manifest file during Stage 2.
- Large raw archives are excluded from Git via `.gitignore`; acquisition scripts and checksum manifests are committed.

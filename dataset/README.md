# Dataset (not in git)

Download the trace files from Zenodo (Dobias et al., 2026b, Version 3):
https://doi.org/10.5281/zenodo.19688865

Place them in this folder with these exact names (sizes in bytes):

| File | Bytes | Traces per group |
|---|---|---|
| ml-kem-512_unprotected.h5 | 623,944,392 | 10,000 |
| ml-kem-512_masked.h5 | 8,867,180,184 | 100,000 |
| sec_decoder_unprotected.h5 | 52,934,040 | 10,000 |
| sec_decoder_masked.h5 | 5,292,108,216 | 1,000,000 |
| sec_sample_cbd_unprotected.h5 | 11,814,040 | 10,000 |
| sec_sample_cbd_masked.h5 | 1,180,108,216 | 1,000,000 |
| sec_decompressed_comparison_unprotected.h5 | 73,594,040 | 10,000 |
| sec_decompressed_comparison_masked.h5 | 7,358,108,216 | 1,000,000 |

Check a download, e.g.:
`python scripts/inspect_mlkem_h5.py dataset/ml-kem-512_unprotected.h5 --md5 27cfc748b69b2a6b12a94ca82f002995`

HDF5 layout: `fixed/input` (one row), `fixed/traces`, `random/inputs`, `random/traces`
(int8 samples, one row per trace, 10 samples per clock cycle).

`*.h5` is listed in `.gitignore`, so these files are never committed.

# Side-channel leakage analysis of ML-KEM-512 FPGA hardware

QM640 Data Analytics Capstone, MS AI/ML, Walsh College. Author: Sandeep Jain.

This project tests whether power traces from an FPGA implementation of ML-KEM-512 (FIPS 203)
leak secret information. It uses Test Vector Leakage Assessment (TVLA) and profiled attacks
(template and MLP). It compares an unprotected design with a masked one.

Data: the public dataset from Dobias et al. (2026b), Zenodo, DOI
[10.5281/zenodo.19688865](https://doi.org/10.5281/zenodo.19688865). The data is about 23.6 GB
and is **not** in this repository. See [`dataset/README.md`](dataset/README.md) for how to get it.

## Research questions and results

| RQ | Question | Result |
|---|---|---|
| RQ1 | Do the unprotected blocks leak (fixed-vs-random TVLA, \|t\| > 4.5, replicated in both halves)? | **Yes**, all four blocks (max \|t\| 17.4 to 90.4 at 10,000 traces/group) |
| RQ2 | Can profiled attacks recover HW(secret byte) from single traces? | **No**: accuracy at the majority baseline, perceived information ≤ 0 |
| RQ3 | Does an MLP do better than a template attack? | **No**: both at chance (McNemar) |
| RQ4 | Does masking remove 1st- and 2nd-order leakage? | **Yes**, none detected with up to 1,000,000 traces/group (detectable d = 0.0087) |

Full tables: [`results/FINDINGS_16Nov2026.md`](results/FINDINGS_16Nov2026.md).

### Post-presentation experiments (faculty feedback, 29 Nov 2026)

1. **Sample sizing, with an experiment** (`scripts/sample_size_experiment.py`).
   - Power-analysis rule: n = 2(4.5 + 1.645)² / d² per group. The study needed 7,553/group for RQ1 and 30,209/group for RQ4.
   - The experiment subsampled N = 25 to 10,000 traces, with 50 repeats per N.
   - Detection reached ~95% close to the predicted N:

     | Block | Predicted N | Detection reached |
     |---|---|---|
     | Decoder | 679 | 1.00 at 750 |
     | CBD | 2,487 | 1.00 at 2,000 |
     | Comparison | 93 | 0.94 at 100 |

   - Random-vs-random control: 0 false alarms at every N.
2. **More MLP configurations** (`scripts/mlp_sweep.py`).
   - 7 architectures, from 3k to 186k weights (including 3 layers, L2 regularisation, tanh and a lower learning rate).
   - 3 seeds × 4 blocks (decoder, CBD, comparison, full design) = 84 runs, plus a learning curve from 1k to 8k profiling traces.
   - 0 of 84 runs beat the majority baseline (p < .05), and 0 of 84 have PI > 0 (best accuracy: config E on the full design, 0.290 vs. 0.280, p = .17).
   - The full design was run locally (`results/mlp_sweep_full/`); the local run reproduced the cloud results for the three components exactly.
   - So the RQ2/RQ3 result is not caused by the size of the network.

Figures: `results/figures/fig_sample_size_experiment.png`, `results/figures/fig_mlp_sweep.png`, `fig_mlp_sweep_dots.png`, `fig_mlp_learning_curve.png`.

## Repository layout

```
scripts/
  inspect_mlkem_h5.py           file structure, MD5 check, quick TVLA preview
  sca_inspect_eda.py            data-quality rules + EDA (incl. trace-energy drift)
  check_secret_byte.py          which input bytes are fixed / random per group
  tvla_orders.py                RQ1/RQ4: 1st + 2nd order TVLA, all traces, both-halves rule
  profiled_eval.py              RQ2/RQ3: template (LDA) vs MLP on independent trials
  label_explorer.py             SNR of candidate labels vs shuffled-label null
  sample_size_experiment.py     NEW: empirical detection rate vs N, false-alarm check
  mlp_sweep.py                  NEW: 7 MLP configs x 3 seeds + learning curve
  make_experiment_figures.py    NEW: figures for the two experiments
  large_files_tvla_trajectory.py  NEW: streaming max|t| vs traces for the GB files (later work)
  make_slide_figures.py, make_concept_figures.py   figures used in the slides
  legacy/sca_attacks.py         first attack pipeline (superseded, see below)
results/                        outputs (JSON summaries, t-statistics .npz, PNG figures)
  legacy_first_pipeline/        outputs of legacy/sca_attacks.py (kept for transparency)
logs/                           console logs of the runs
dataset/                        put the .h5 files here (git-ignored)
run.txt                         every command in run order
```

## How to reproduce

```bash
python -m pip install -r requirements.txt
# download the .h5 files into dataset/ (see dataset/README.md), then from the repo root:
python scripts/tvla_orders.py --file dataset/sec_decoder_unprotected.h5 --out results/tvla_decoder_unprot
python scripts/sample_size_experiment.py --data dataset --out results/sample_size --reps 50
python scripts/mlp_sweep.py --data dataset --out results/mlp_sweep
```

[`run.txt`](run.txt) lists every command. The three small unprotected sub-module files
(~140 MB in total) are enough for the two new experiments. The masked files (1.2 to 8.9 GB)
are streamed, so they run on a normal laptop but take minutes each.

Tested with Python 3.11, numpy 2.5, scipy 1.18, scikit-learn 1.9, h5py 3.16 and matplotlib 3.11.
MLP numbers can differ in the third decimal between scikit-learn versions.

## Note on the legacy pipeline

`scripts/legacy/sca_attacks.py` attacked the TVLA *fixed* group. Each file has only one fixed
secret, so its "guessing entropy = 1 / success rate = 100%" results are a single trial. A
shuffled-label control also produced confident "wins". Those results are therefore **not
valid evidence**. `profiled_eval.py` replaces it and evaluates on the random group (a different
secret on every trace) with a held-out split, a permutation test and perceived information.

## Limitations and future work

- The tests are univariate, 1st and 2nd order only. Higher-order and multivariate leakage were not tested.
- Labels are byte-level Hamming weights. Other leakage models may do better.
- Later work:
  - Full-file trajectories for the masked GB files (`large_files_tvla_trajectory.py`).
  - Sequence models (CNN/LSTM/Transformer) on raw traces.

## References

Dobias, P., Aikata, A., Rezaeezade, A., Batina, L., Malina, L., & Gerlich, T. (2026a). Two birds, one mask:
Side-channel-resistant unified hardware for ML-DSA and ML-KEM. *PeerJ Computer Science, 12*, Article e4003.
https://doi.org/10.7717/peerj-cs.4003

Dobias, P., Aikata, A., Rezaeezade, A., Batina, L., Malina, L., & Gerlich, T. (2026b). *Two birds, one mask:
Side-channel-resistant unified hardware for ML-DSA and ML-KEM (source code and datasets)* (Version 3)
[Data set]. Zenodo. https://doi.org/10.5281/zenodo.19688865

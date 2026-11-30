#!/usr/bin/env python3
"""Empirical check of the a-priori power analysis (TVLA, unprotected component files).

For each block and each N (traces per group) the fixed and random groups are subsampled R times and the
study's TVLA rule is applied: a leak is detected if some sample point has |t| > 4.5 with the same sign in
BOTH halves (each half holds N/2 traces per group). Outputs per block:
  * detection rate vs N  (empirical power)  -- compared with the power-analysis prediction
  * false-alarm rate vs N: the same rule on random-vs-random splits, where H0 is true by construction
  * mean max |t| vs N, against the theory curve  t = d_max * sqrt(N/2)

Usage:  python sample_size_experiment.py --data <folder with *_unprotected.h5> --out <folder>
        (full design, local: --files "Full design=ml-kem-512_unprotected.h5"; needs ~2.5 GB RAM)
"""
import argparse, json, os
import numpy as np
import h5py

Z_A, Z_B, THR = 4.5, 1.645, 4.5
BLOCKS = [("Decoder", "sec_decoder_unprotected.h5"),
          ("CBD sampler", "sec_sample_cbd_unprotected.h5"),
          ("Comparison", "sec_decompressed_comparison_unprotected.h5")]
NS = [25, 50, 100, 200, 300, 500, 750, 1000, 2000, 5000, 10000]


def welch_t(a, b):
    ma, mb = a.mean(0), b.mean(0)
    va, vb = a.var(0, ddof=1), b.var(0, ddof=1)
    return (ma - mb) / np.sqrt(va / len(a) + vb / len(b) + 1e-12)


def detect(F, R, idx_f, idx_r):
    """study rule: |t| > 4.5, same sign, in both halves"""
    hf, hr = len(idx_f) // 2, len(idx_r) // 2
    t1 = welch_t(F[idx_f[:hf]], R[idx_r[:hr]])
    t2 = welch_t(F[idx_f[hf:]], R[idx_r[hr:]])
    both = (np.abs(t1) > THR) & (np.abs(t2) > THR) & (np.sign(t1) == np.sign(t2))
    t_all = welch_t(F[idx_f], R[idx_r])
    return bool(both.any()), int(both.sum()), float(np.abs(t_all).max())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--reps", type=int, default=50)
    ap.add_argument("--files", nargs="*", help="Name=file.h5 entries; default = 3 unprotected components")
    a = ap.parse_args()
    blocks = BLOCKS if not a.files else [tuple(x.split("=", 1)) for x in a.files]
    os.makedirs(a.out, exist_ok=True)
    rng = np.random.default_rng(0)
    summary = {}
    for name, fn in blocks:
        with h5py.File(os.path.join(a.data, fn), "r") as f:
            F = np.asarray(f["fixed/traces"], dtype=np.float32)
            R = np.asarray(f["random/traces"], dtype=np.float32)
        nF, nR = len(F), len(R)
        sp = np.sqrt((F.var(0, ddof=1) + R.var(0, ddof=1)) / 2) + 1e-9
        d = np.abs(F.mean(0) - R.mean(0)) / sp
        d_max = float(d.max())
        n_single = 2 * (Z_A + Z_B) ** 2 / d_max ** 2          # per group, one test, 95% power
        n_rule = 2 * n_single                                 # both-halves rule: each half needs n_single
        rows = []
        for N in NS:
            if N > min(nF, nR):
                continue
            det, maxt, fa = [], [], []
            for _ in range(a.reps):
                i_f = rng.choice(nF, N, replace=False)
                i_r = rng.choice(nR, N, replace=False)
                hit, _, mt = detect(F, R, i_f, i_r)
                det.append(hit); maxt.append(mt)
                if 2 * N <= nR:                               # false alarms: random vs random (H0 true)
                    perm = rng.permutation(nR)[: 2 * N]
                    fa.append(detect(R, R, perm[:N], perm[N:])[0])
            rows.append(dict(N=N, detection_rate=float(np.mean(det)), mean_max_t=float(np.mean(maxt)),
                             false_alarm_rate=(float(np.mean(fa)) if fa else None),
                             theory_max_t=float(d_max * np.sqrt(N / 2))))
            print(f"{name:12s} N={N:6d}  detect {np.mean(det):.2f}  max|t| {np.mean(maxt):6.1f}  "
                  f"false alarm {np.mean(fa) if fa else float('nan'):.2f}", flush=True)
        summary[name] = dict(d_max=d_max, n_pred_single_test=float(np.ceil(n_single)),
                             n_pred_both_halves=float(np.ceil(n_rule)), reps=a.reps, rows=rows)
    with open(os.path.join(a.out, "sample_size_summary.json"), "w") as fh:
        json.dump(summary, fh, indent=2)
    print("saved", a.out)


if __name__ == "__main__":
    main()

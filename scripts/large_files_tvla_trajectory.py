#!/usr/bin/env python3
"""LATER ADDITION (run locally, large files): max |t| as traces accumulate, 1st and 2nd order.

Streams fixed and random traces in acquisition order with running raw-moment sums (x, x^2, x^3, x^4 per sample
point and group), so memory stays O(T) even for 1,000,000 traces x 41,800 samples. At each checkpoint N it
computes the Welch t at 1st order and at 2nd order (centred square, via central moments) and records
max |t| and the number of points above 4.5. Shows that masked traces stay below 4.5 at every N, i.e. the
'no leak' result is not caused by too few traces.

Usage (from run_dir):
  python scripts\\large_files_tvla_trajectory.py --file ..\\run_setup\\dataset\\sec_decoder_masked.h5 --out results\\trajectory_decoder_masked
"""
import argparse, json, os, time
import numpy as np
import h5py

CHECKPOINTS = [1_000, 2_000, 5_000, 10_000, 20_000, 50_000, 100_000, 200_000, 500_000, 1_000_000]


class Moments:
    def __init__(self, T):
        self.n = 0
        self.S = np.zeros((4, T))

    def add(self, x):
        x = x.astype(np.float64)
        p = x
        for k in range(4):
            self.S[k] += p.sum(0)
            if k < 3:
                p = p * x
        self.n += len(x)

    def stats(self):
        n = self.n
        m, e2, e3, e4 = (self.S[k] / n for k in range(4))
        var = np.maximum(e2 - m ** 2, 0)
        c4 = e4 - 4 * m * e3 + 6 * m ** 2 * e2 - 3 * m ** 4          # E[(x - m)^4]
        var2 = np.maximum(c4 - var ** 2, 0)                          # variance of (x - m)^2
        return n, m, var, var2


def t_stats(a, b):
    na, ma, va, v2a = a.stats()
    nb, mb, vb, v2b = b.stats()
    t1 = (ma - mb) / np.sqrt(va / na + vb / nb + 1e-12)
    t2 = (va - vb) / np.sqrt(v2a / na + v2b / nb + 1e-12)
    return t1, t2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--chunk-values", type=int, default=6_000_000, help="values read per chunk (memory knob)")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    t0 = time.time()
    rows = []
    with h5py.File(a.file, "r") as f:
        dF, dR = f["fixed/traces"], f["random/traces"]
        n_max = min(dF.shape[0], dR.shape[0]); T = dF.shape[1]
        step = max(1, a.chunk_values // T)
        cps = [c for c in CHECKPOINTS if c <= n_max] + ([n_max] if n_max not in CHECKPOINTS else [])
        MF, MR = Moments(T), Moments(T)
        done = 0
        for cp in cps:
            while done < cp:
                e = min(done + step, cp)
                MF.add(np.asarray(dF[done:e])); MR.add(np.asarray(dR[done:e]))
                done = e
            t1, t2 = t_stats(MF, MR)
            rows.append(dict(N=cp, max_abs_t1=float(np.abs(t1).max()), n_over_1=int((np.abs(t1) > 4.5).sum()),
                             max_abs_t2=float(np.abs(t2).max()), n_over_2=int((np.abs(t2) > 4.5).sum())))
            print(f"N={cp:>9,}  max|t| 1st {rows[-1]['max_abs_t1']:6.2f} ({rows[-1]['n_over_1']} pts > 4.5)   "
                  f"2nd {rows[-1]['max_abs_t2']:6.2f} ({rows[-1]['n_over_2']} pts)   {time.time() - t0:6.0f}s", flush=True)
    out = dict(file=os.path.basename(a.file), samples=T, traces_per_group=n_max, rows=rows,
               note="running sums in acquisition order; t2 uses each group's own mean (centred square)")
    with open(os.path.join(a.out, "trajectory_summary.json"), "w") as fh:
        json.dump(out, fh, indent=2)
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(5.5, 3), dpi=200)
        N = [r["N"] for r in rows]
        ax.plot(N, [r["max_abs_t1"] for r in rows], "-o", color="#1C3678", ms=3, label="1st order")
        ax.plot(N, [r["max_abs_t2"] for r in rows], "-o", color="#1A9988", ms=3, label="2nd order")
        ax.axhline(4.5, color="#EB5600", ls="--", lw=1, label="|t| = 4.5")
        ax.set_xscale("log"); ax.set_xlabel("traces per group"); ax.set_ylabel("max |t|")
        ax.set_title(os.path.basename(a.file), fontsize=9); ax.legend(fontsize=8, frameon=False)
        plt.tight_layout(); plt.savefig(os.path.join(a.out, "trajectory.png"))
    except Exception as exc:
        print("plot skipped:", exc)
    print("saved", a.out)


if __name__ == "__main__":
    main()

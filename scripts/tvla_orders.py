#!/usr/bin/env python3
"""
tvla_orders.py -- first- and second-order fixed-vs-random TVLA (RQ1, RQ4).

One streaming pass over each HDF5 file. For every sample point it keeps EXACT
int64 sums of x, x^2, x^3, x^4 (the traces are int8, so these cannot overflow
for up to ~3e10 traces), separately for:
  - half A (first half of each group, in acquisition order)
  - half B (second half)
  - "matched": the first --matched traces of each group (default 10,000),
    so masked files can be compared with the 10,000-trace unprotected files
    at the SAME sample size (|t| grows with sqrt(n), so raw |t| values from
    different n are not comparable).

From these sums:
  first order  : Welch t on the raw samples x
  second order : Welch t on y = (x - mean_group)^2, the univariate
                 centred-square pre-processing of Schneider & Moradi (2015).
                 mean(y) = central moment m2, var(y) = m4 - m2^2.

A point is reported as "flagged" when |t| > 4.5 on all traces, and as
"replicated" when it is also flagged, with the same sign, in BOTH halves --
the replication rule stated in the report (Confidence in the Results).

Raw (not z-scored) samples are used, as in standard TVLA (ISO/IEC 17825).

Usage:
  python scripts\\tvla_orders.py --file dataset\\sec_sample_cbd_masked.h5 --out results\\tvla_cbd_masked
  python scripts\\tvla_orders.py --file ... --max-traces 200000     (cap per group)
"""
import argparse, json, os, time
import numpy as np
import h5py
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

THRESH = 4.5


class Acc:
    """Exact power sums per sample point."""
    def __init__(self, L):
        self.n = 0
        self.s = [np.zeros(L, dtype=np.int64) for _ in range(4)]

    def add(self, block_i8):
        x = block_i8.astype(np.int64)
        self.n += x.shape[0]
        p = x
        for k in range(4):
            self.s[k] += p.sum(axis=0)
            if k < 3:
                p = p * x

    def __add__(self, other):
        out = Acc(len(self.s[0]))
        out.n = self.n + other.n
        out.s = [a + b for a, b in zip(self.s, other.s)]
        return out

    def moments(self):
        """mean, var(x) [unbiased], mean(y), var(y) [unbiased] with y=(x-mean)^2."""
        n = float(self.n)
        e1, e2, e3, e4 = (s.astype(np.float64) / n for s in self.s)
        mu = e1
        m2 = e2 - mu ** 2
        m4 = e4 - 4 * mu * e3 + 6 * mu ** 2 * e2 - 3 * mu ** 4
        var1 = m2 * n / (n - 1)
        var2 = np.maximum(m4 - m2 ** 2, 0) * n / (n - 1)
        return mu, var1, m2, var2


def welch(a, b):
    """Return (t1, t2, d1): first/second-order Welch t and first-order Cohen's d."""
    mu_a, v1a, y_a, v2a = a.moments()
    mu_b, v1b, y_b, v2b = b.moments()
    na, nb = float(a.n), float(b.n)
    t1 = (mu_a - mu_b) / np.sqrt(v1a / na + v1b / nb + 1e-30)
    t2 = (y_a - y_b) / np.sqrt(v2a / na + v2b / nb + 1e-30)
    d1 = (mu_a - mu_b) / np.sqrt((v1a + v1b) / 2 + 1e-30)
    return t1, t2, d1


def stream_group(ds, n_use, matched, block_values=6_000_000, label=""):
    L = ds.shape[1]
    half = n_use // 2
    A, B, M = Acc(L), Acc(L), Acc(L)
    rows = max(1, block_values // L)
    if ds.chunks:
        rows = max(ds.chunks[0], (rows // ds.chunks[0]) * ds.chunks[0])
    t0 = time.time()
    for s in range(0, n_use, rows):
        e = min(s + rows, n_use)
        x = np.asarray(ds[s:e])
        # split the block at the half boundary and at the matched boundary
        for lo, hi in ((s, min(e, half)), (max(s, half), e)):
            if lo >= hi:
                continue
            part = x[lo - s:hi - s]
            (A if hi <= half else B).add(part)
        if s < matched:
            M.add(x[: min(e, matched) - s])
        if (s // rows) % 50 == 0:
            done = e / n_use
            el = time.time() - t0
            print(f"    {label}: {e:,}/{n_use:,} traces ({done:.0%}), "
                  f"{el:.0f}s elapsed, ~{el / done - el:.0f}s left", flush=True)
    return A, B, M


def summarize(t, spc):
    flagged = np.abs(t) > THRESH
    cycles = np.unique(np.nonzero(flagged)[0] // spc)
    return dict(max_abs_t=float(np.max(np.abs(t))),
                argmax_sample=int(np.argmax(np.abs(t))),
                flagged_samples=int(flagged.sum()),
                flagged_cycles=int(len(cycles)),
                total_cycles=int(np.ceil(len(t) / spc)))


def replicated(t_full, tA, tB):
    f = np.abs(t_full) > THRESH
    same = (np.abs(tA) > THRESH) & (np.abs(tB) > THRESH) & (np.sign(tA) == np.sign(tB))
    return int((f & same).sum())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-traces", type=int, default=0, help="cap per group (0 = all)")
    ap.add_argument("--matched", type=int, default=10000)
    ap.add_argument("--samples-per-cycle", type=int, default=10)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    name = os.path.basename(a.file)
    print(f"File: {name}", flush=True)

    with h5py.File(a.file, "r") as f:
        dsF, dsR = f["fixed/traces"], f["random/traces"]
        n_use = min(dsF.shape[0], dsR.shape[0])
        if a.max_traces:
            n_use = min(n_use, a.max_traces)
        matched = min(a.matched, n_use)
        L = dsF.shape[1]
        print(f"  {n_use:,} traces per group used (file holds {dsF.shape[0]:,}/{dsR.shape[0]:,}), "
              f"{L:,} samples each", flush=True)
        FA, FB, FM = stream_group(dsF, n_use, matched, label="fixed")
        RA, RB, RM = stream_group(dsR, n_use, matched, label="random")

    t1, t2, d1 = welch(FA + FB, RA + RB)
    t1A, t2A, _ = welch(FA, RA)
    t1B, t2B, _ = welch(FB, RB)
    t1M, t2M, _ = welch(FM, RM)
    spc = a.samples_per_cycle

    res = dict(file=name, traces_per_group=n_use, samples=L, samples_per_cycle=spc,
               matched_traces_per_group=matched, threshold=THRESH,
               preprocessing="raw int8 samples; 2nd order = centred square per group",
               first_order=dict(all=summarize(t1, spc), matched=summarize(t1M, spc),
                                replicated_in_both_halves=replicated(t1, t1A, t1B),
                                max_abs_cohens_d=float(np.max(np.abs(d1)))),
               second_order=dict(all=summarize(t2, spc), matched=summarize(t2M, spc),
                                 replicated_in_both_halves=replicated(t2, t2A, t2B)))
    with open(os.path.join(a.out, "tvla_orders_summary.json"), "w") as fh:
        json.dump(res, fh, indent=2)
    np.savez_compressed(os.path.join(a.out, "tvla_orders_t.npz"),
                        t1=t1, t2=t2, t1_matched=t1M, t2_matched=t2M,
                        t1_halfA=t1A, t1_halfB=t1B, t2_halfA=t2A, t2_halfB=t2B)

    fig, ax = plt.subplots(2, 1, figsize=(11, 5.5), sharex=True)
    for axi, t, tm, lab in ((ax[0], t1, t1M, "First order"), (ax[1], t2, t2M, "Second order (centred square)")):
        axi.plot(t, lw=0.6, label=f"all {n_use:,} traces/group")
        if n_use > matched:
            axi.plot(tm, lw=0.6, alpha=0.8, label=f"first {matched:,} traces/group")
        for h in (THRESH, -THRESH):
            axi.axhline(h, color="r", ls="--", lw=0.8)
        axi.set_ylabel("t"); axi.set_title(lab, fontsize=10); axi.legend(fontsize=8, loc="upper right")
    ax[1].set_xlabel("Sample index")
    fig.suptitle(f"Fixed-vs-random TVLA: {name}  (|t| = 4.5 dashed)", fontsize=11)
    fig.tight_layout()
    fig.savefig(os.path.join(a.out, "tvla_orders.png"), dpi=200)
    plt.close(fig)

    fo, so = res["first_order"], res["second_order"]
    print(f"  1st order: max|t|={fo['all']['max_abs_t']:.1f}, flagged samples={fo['all']['flagged_samples']}, "
          f"cycles={fo['all']['flagged_cycles']}/{fo['all']['total_cycles']}, replicated={fo['replicated_in_both_halves']}; "
          f"at {matched:,}: max|t|={fo['matched']['max_abs_t']:.1f}, flagged={fo['matched']['flagged_samples']}")
    print(f"  2nd order: max|t|={so['all']['max_abs_t']:.1f}, flagged samples={so['all']['flagged_samples']}, "
          f"cycles={so['all']['flagged_cycles']}/{so['all']['total_cycles']}, replicated={so['replicated_in_both_halves']}; "
          f"at {matched:,}: max|t|={so['matched']['max_abs_t']:.1f}, flagged={so['matched']['flagged_samples']}")
    print(f"  saved: {a.out}")


if __name__ == "__main__":
    main()

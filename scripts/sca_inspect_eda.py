#!/usr/bin/env python3
"""
sca_inspect_eda.py  --  Step 3/4/5 helper for the ML-KEM side-channel capstone.

What it does for ONE HDF5 file from the Zenodo record (doi 10.5281/zenodo.19688865):
  1. Prints the file structure and the 'settings' group (raw unit, sample rate, ...).
  2. Applies the data-quality rules (missing values, outliers, duplicates).
  3. Builds EDA figures and a first-order TVLA preview.
  4. Checks whether the secret key varies across the random traces (decides if
     key-recovery labels can be built).
Outputs go to --out (CSV tables + PNG figures). Nothing is downloaded.

Usage:
  pip install h5py numpy matplotlib
  python sca_inspect_eda.py --file sec_decoder_unprotected.h5 --out results/decoder_unprot
Optional: --max-traces 30209 (per group)  --samples-per-cycle 10  --mad-z 5
"""
import argparse, hashlib, json, os, sys
import numpy as np
import h5py
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

TVLA_THRESHOLD = 4.5


def find_datasets(f):
    """Return dict of {path: dataset} for every dataset in the file."""
    found = {}
    def visit(name, obj):
        if isinstance(obj, h5py.Dataset):
            found[name] = obj
    f.visititems(visit)
    return found


def pick(found, group, kind):
    """Pick the dataset for group ('fixed'/'random') and kind ('trace'/'input')."""
    cands = [p for p in found if group in p.lower() and kind in p.lower()]
    return sorted(cands, key=len)[0] if cands else None


def print_structure(f, found, out):
    lines = []
    for p, d in sorted(found.items()):
        lines.append(f"{p}  shape={d.shape}  dtype={d.dtype}")
    for k, v in f.attrs.items():
        lines.append(f"[file attr] {k} = {v}")
    for p, d in found.items():
        if "setting" in p.lower() and d.size < 200:
            lines.append(f"[settings] {p} = {d[()]}")
    txt = "\n".join(lines)
    print(txt)
    with open(os.path.join(out, "structure.txt"), "w") as fh:
        fh.write(txt + "\n")


def scan_group(ds, max_traces, chunk=2000):
    """Pass 1: per-trace quality flags, energy and hash. Reads in chunks."""
    n = min(ds.shape[0], max_traces)
    L = ds.shape[1]
    energy = np.full(n, np.nan)
    nonfinite = np.zeros(n, bool)
    constant = np.zeros(n, bool)
    saturated = np.zeros(n, bool)
    hashes = []
    for s in range(0, n, chunk):
        x = np.asarray(ds[s:s + chunk])
        xf = x.astype(np.float64)
        fin = np.isfinite(xf).all(axis=1)
        nonfinite[s:s + len(x)] = ~fin
        xf[~fin] = 0.0
        constant[s:s + len(x)] = (xf.std(axis=1) == 0) & fin
        c = xf - xf.mean(axis=1, keepdims=True)
        energy[s:s + len(x)] = (c ** 2).mean(axis=1)
        if np.issubdtype(x.dtype, np.integer):
            lo, hi = np.iinfo(x.dtype).min, np.iinfo(x.dtype).max
            saturated[s:s + len(x)] = ((x == lo) | (x == hi)).mean(axis=1) > 0.01
        for row in x:
            hashes.append(hashlib.md5(np.ascontiguousarray(row).tobytes()).hexdigest())
    return dict(n=n, L=L, energy=energy, nonfinite=nonfinite, constant=constant,
                saturated=saturated, hashes=np.array(hashes))


def quality_flags(scan, mad_z):
    e = scan["energy"].copy()
    ok = ~(scan["nonfinite"] | scan["constant"])
    med = np.nanmedian(e[ok])
    mad = np.nanmedian(np.abs(e[ok] - med)) or 1e-12
    rz = 0.6745 * np.abs(e - med) / mad
    outlier = ok & (rz > mad_z)
    # duplicates: keep first occurrence of each identical trace
    _, first = np.unique(scan["hashes"], return_index=True)
    dup = np.ones(scan["n"], bool)
    dup[first] = False
    remove = scan["nonfinite"] | scan["constant"] | scan["saturated"] | outlier | dup
    return dict(missing_nonfinite=int(scan["nonfinite"].sum()),
                missing_constant=int(scan["constant"].sum()),
                saturated=int(scan["saturated"].sum()),
                outliers=int(outlier.sum()),
                duplicates=int(dup.sum()),
                removed_total=int(remove.sum()),
                kept=int((~remove).sum())), remove, rz


def welford_sums(ds, keep_idx, chunk=2000):
    """Sum and sum of squares per sample point over kept traces."""
    L = ds.shape[1]
    s1 = np.zeros(L); s2 = np.zeros(L); n = 0
    keep_idx = np.asarray(keep_idx)
    for s in range(0, ds.shape[0], chunk):
        sel = keep_idx[(keep_idx >= s) & (keep_idx < s + chunk)] - s
        if sel.size == 0:
            continue
        x = np.asarray(ds[s:s + chunk])[sel].astype(np.float64)
        # per-trace z-score normalisation (removes the raw-unit dependence)
        x = (x - x.mean(axis=1, keepdims=True)) / (x.std(axis=1, keepdims=True) + 1e-12)
        s1 += x.sum(axis=0); s2 += (x ** 2).sum(axis=0); n += len(x)
    return s1, s2, n


def welch_t(a, b):
    (s1a, s2a, na), (s1b, s2b, nb) = a, b
    ma, mb = s1a / na, s1b / nb
    va = (s2a - na * ma ** 2) / (na - 1)
    vb = (s2b - nb * mb ** 2) / (nb - 1)
    t = (ma - mb) / np.sqrt(va / na + vb / nb + 1e-30)
    d = (ma - mb) / np.sqrt((va + vb) / 2 + 1e-30)  # Cohen's d (equal-size approx.)
    return t, d, ma, mb


def key_variation(ds_in, max_rows=5000, key_bytes=1632):
    """How many distinct secret keys / inputs appear in the random group?"""
    x = np.asarray(ds_in[:max_rows])
    out = dict(rows=int(x.shape[0]), width=int(x.shape[1]) if x.ndim > 1 else 1,
               unique_full_inputs=int(len({r.tobytes() for r in x})))
    if x.ndim > 1 and x.shape[1] >= key_bytes:
        out["unique_secret_keys"] = int(len({r[:key_bytes].tobytes() for r in x}))
        out["unique_ciphertexts"] = int(len({r[key_bytes:key_bytes + 768].tobytes() for r in x}))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-traces", type=int, default=30209, help="per group")
    ap.add_argument("--samples-per-cycle", type=int, default=10)
    ap.add_argument("--mad-z", type=float, default=5.0)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    name = os.path.basename(a.file)

    with h5py.File(a.file, "r") as f:
        found = find_datasets(f)
        print_structure(f, found, a.out)
        P = {g: dict(tr=pick(found, g, "trace"), inp=pick(found, g, "input")) for g in ("fixed", "random")}
        for g in P:
            if P[g]["tr"] is None:
                sys.exit(f"Could not find {g} traces. See structure.txt and edit pick().")
        scans, flags, keep = {}, {}, {}
        for g in P:
            ds = f[P[g]["tr"]]
            scans[g] = scan_group(ds, a.max_traces)
            flags[g], remove, rz = quality_flags(scans[g], a.mad_z)
            keep[g] = np.where(~remove)[0]
            scans[g]["rz"] = rz; scans[g]["remove"] = remove
            flags[g].update(file=name, group=g, traces_found=int(ds.shape[0]),
                            traces_used=int(scans[g]["n"]), samples=int(scans[g]["L"]))
        # TVLA preview on kept, z-scored traces
        sums = {g: welford_sums(f[P[g]["tr"]], keep[g]) for g in P}
        t, d, mf, mr = welch_t(sums["fixed"], sums["random"])
        flagged = np.where(np.abs(t) > TVLA_THRESHOLD)[0]
        cyc = np.unique(flagged // a.samples_per_cycle)
        # key variation in random group
        kv = key_variation(f[P["random"]["inp"]]) if P["random"]["inp"] else {}
        kv_fixed = key_variation(f[P["fixed"]["inp"]]) if P["fixed"]["inp"] else {}

    # ---- tables
    import csv
    cols = ["file", "group", "traces_found", "traces_used", "samples", "missing_nonfinite",
            "missing_constant", "saturated", "outliers", "duplicates", "removed_total", "kept"]
    with open(os.path.join(a.out, "qc_summary.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols); w.writeheader()
        for g in P: w.writerow({c: flags[g][c] for c in cols})
    summary = dict(file=name, tvla_threshold=TVLA_THRESHOLD, max_abs_t=float(np.abs(t).max()),
                   argmax_sample=int(np.abs(t).argmax()), flagged_points=int(flagged.size),
                   flagged_clock_cycles=int(cyc.size), samples_per_cycle_assumed=a.samples_per_cycle,
                   n_fixed_kept=int(keep["fixed"].size), n_random_kept=int(keep["random"].size),
                   max_abs_d=float(np.abs(d).max()),
                   random_inputs=kv, fixed_inputs=kv_fixed)
    with open(os.path.join(a.out, "eda_summary.json"), "w") as fh:
        json.dump(summary, fh, indent=2)
    np.savetxt(os.path.join(a.out, "tvla_t.csv"), t, delimiter=",")
    np.savetxt(os.path.join(a.out, "tvla_flagged_samples.csv"), flagged, fmt="%d")

    # ---- figures
    x = np.arange(len(t)) / a.samples_per_cycle
    fig, ax = plt.subplots(2, 1, figsize=(7, 5), sharex=True)
    ax[0].plot(x, mf, lw=0.6, label="Fixed"); ax[0].plot(x, mr, lw=0.6, label="Random", alpha=0.7)
    ax[0].set_ylabel("Mean (z-score)"); ax[0].legend(); ax[0].set_title(f"Mean trace by group: {name}")
    ax[1].plot(x, mf - mr, lw=0.6, color="k"); ax[1].set_ylabel("Fixed − random")
    ax[1].set_xlabel("Clock cycle (assumed %d samples per cycle)" % a.samples_per_cycle)
    fig.tight_layout(); fig.savefig(os.path.join(a.out, "fig_mean_traces.png"), dpi=200); plt.close(fig)

    fig, ax = plt.subplots(1, 2, figsize=(9, 3.6))
    for g in P:
        e = scans[g]["energy"]; ax[0].hist(np.log10(e[np.isfinite(e) & (e > 0)]), bins=80, alpha=0.6, label=g.capitalize())
        ax[1].plot(np.arange(len(e)), e, ".", ms=1, alpha=0.5, label=g.capitalize())
    ax[0].set_xlabel("log10 trace energy"); ax[0].set_ylabel("Traces"); ax[0].legend()
    ax[0].set_title("Trace energy distribution")
    ax[1].set_xlabel("Trace index (acquisition order)"); ax[1].set_ylabel("Trace energy")
    ax[1].set_title("Drift check"); ax[1].legend()
    fig.tight_layout(); fig.savefig(os.path.join(a.out, "fig_energy_drift.png"), dpi=200); plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 3.2))
    ax.plot(x, np.abs(t), lw=0.6); ax.axhline(TVLA_THRESHOLD, color="r", ls="--", lw=0.8, label="|t| = 4.5")
    ax.set_xlabel("Clock cycle"); ax.set_ylabel("|t|"); ax.legend()
    ax.set_title(f"First-order TVLA preview: {name}")
    fig.tight_layout(); fig.savefig(os.path.join(a.out, "fig_tvla_preview.png"), dpi=200); plt.close(fig)

    print("\n=== QC summary ===")
    for g in P: print({c: flags[g][c] for c in cols})
    print("\n=== EDA summary ===")
    print(json.dumps(summary, indent=2))
    print("\nDone.")


if __name__ == "__main__":
    main()

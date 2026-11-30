#!/usr/bin/env python3
"""
inspect_mlkem_h5.py  --  Week-1 inspector for the "Two Birds, One Mask" HDF5 trace files
(Zenodo record 10.5281/zenodo.19688865).

What it does
  1. (optional) checks the file's MD5 checksum against the value on the Zenodo record
  2. prints the full HDF5 tree: groups, datasets, shapes, dtypes, chunking, compression, attributes
  3. prints everything in the 'settings' group (oscilloscope / sampling info)
  4. for the fixed and random sets: trace count, samples per trace, value range, clipping check
  5. analyses the input bytes: which byte positions vary, and for ML-KEM-512 whether the
     secret key / ciphertext / shared key are constant or change from trace to trace
  6. saves an overview figure (mean traces, a few raw traces, value histogram)
  7. (optional, --tvla) streaming fixed-vs-random Welch t-test (TVLA preview for Week 2)
  8. saves summary.txt and summary.json -> use these to fill the data dictionary in your report

Usage
  python inspect_mlkem_h5.py ml-kem-512_unprotected.h5
  python inspect_mlkem_h5.py ml-kem-512_unprotected.h5 --md5 27cfc748b69b2a6b12a94ca82f002995
  python inspect_mlkem_h5.py ml-kem-512_unprotected.h5 --tvla
  python inspect_mlkem_h5.py ml-kem-512_unprotected.h5 --tvla --max-tvla 20000

Requires: pip install h5py numpy matplotlib
The script only reads the file (it never modifies it) and reads big arrays in chunks,
so it also works for the multi-GB masked files later.
"""
import argparse
import hashlib
import json
import os
import sys

import numpy as np
import h5py
import matplotlib
matplotlib.use("Agg")  # save figures to files; no display needed
import matplotlib.pyplot as plt

# ML-KEM-512 input byte map, from the Zenodo record (end index is exclusive here)
KEM512_RANGES = {
    "secret_key": (0, 1632),     # bytes 0-1631
    "ciphertext": (1632, 2400),  # bytes 1632-2399
    "shared_key": (2400, 2432),  # bytes 2400-2431
}
KEM512_WIDTH = 2432
TVLA_THRESHOLD = 4.5

LINES = []


def log(msg=""):
    print(msg)
    LINES.append(str(msg))


# ----------------------------------------------------------------------------
# small helpers
# ----------------------------------------------------------------------------
def human_bytes(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.1f} {unit}"
        n /= 1024


def md5sum(path, block=1 << 20):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(block)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def to_py(x):
    """Make attribute / dataset values printable and JSON-friendly."""
    if isinstance(x, bytes):
        return x.decode("utf-8", errors="replace")
    if isinstance(x, np.ndarray):
        return x.tolist()
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating,)):
        return float(x)
    return x


def to_ranges(idx):
    """[0,1,2,5,6] -> '0-2, 5-6'"""
    idx = [int(i) for i in idx]
    if not idx:
        return "none"
    out, start, prev = [], idx[0], idx[0]
    for i in idx[1:]:
        if i == prev + 1:
            prev = i
            continue
        out.append((start, prev))
        start = prev = i
    out.append((start, prev))
    return ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in out)


def auto_chunk(row_len, target_bytes=128e6):
    """How many rows to read at once so a float64 chunk stays near target_bytes."""
    return int(max(1, target_bytes // (max(1, row_len) * 8)))


# ----------------------------------------------------------------------------
# structure
# ----------------------------------------------------------------------------
def print_attrs(obj, indent):
    for k in obj.attrs.keys():
        log(f"{indent}@{k} = {to_py(obj.attrs[k])!r}")


def describe_tree(f, summary):
    log("=" * 78)
    log("HDF5 TREE")
    log("=" * 78)
    summary["datasets"] = {}
    print_attrs(f, "  ")

    def visit(name, obj):
        depth = name.count("/")
        indent = "  " * (depth + 1)
        short = name.split("/")[-1]
        if isinstance(obj, h5py.Group):
            log(f"{indent}{short}/   (group)")
            print_attrs(obj, indent + "  ")
        elif isinstance(obj, h5py.Dataset):
            nbytes = int(np.prod(obj.shape, dtype=np.int64)) * obj.dtype.itemsize if obj.shape else obj.dtype.itemsize
            log(f"{indent}{short}   shape={obj.shape}  dtype={obj.dtype}  "
                f"size={human_bytes(nbytes)}  chunks={obj.chunks}  compression={obj.compression}")
            print_attrs(obj, indent + "  ")
            summary["datasets"][name] = {
                "shape": list(obj.shape), "dtype": str(obj.dtype), "bytes": nbytes,
                "chunks": list(obj.chunks) if obj.chunks else None, "compression": obj.compression,
            }

    f.visititems(visit)
    log()


def print_settings(f, summary):
    log("=" * 78)
    log("SETTINGS GROUP (oscilloscope / sampling info)")
    log("=" * 78)
    if "settings" not in f:
        log("  (no 'settings' group found at the top level)")
        log()
        return
    out = {}

    def walk(g, indent, store):
        for k, v in g.items():
            if isinstance(v, h5py.Group):
                log(f"{indent}{k}/")
                store[k] = {}
                walk(v, indent + "  ", store[k])
            else:
                size = int(np.prod(v.shape, dtype=np.int64)) if v.shape else 1
                if size <= 64:
                    val = to_py(v[()])
                    log(f"{indent}{k} = {val!r}")
                    store[k] = val
                else:
                    log(f"{indent}{k}  shape={v.shape} dtype={v.dtype} (too large to print)")
                    store[k] = f"array shape={list(v.shape)}"
        for k in g.attrs.keys():
            val = to_py(g.attrs[k])
            log(f"{indent}@{k} = {val!r}")
            store["@" + k] = val

    walk(f["settings"], "  ", out)
    summary["settings"] = out
    log()


def open_sets(f):
    """Return {'fixed': {'traces': ds, 'inputs': ds}, 'random': {...}} (handles input / inputs)."""
    sets = {}
    for label in ("fixed", "random"):
        if label not in f:
            continue
        g = f[label]
        traces = g["traces"] if "traces" in g else None
        inputs = None
        for key in ("inputs", "input"):
            if key in g:
                inputs = g[key]
                break
        sets[label] = {"traces": traces, "inputs": inputs}
    return sets


# ----------------------------------------------------------------------------
# traces
# ----------------------------------------------------------------------------
def trace_stats(label, ds, n_preview, summary):
    log(f"--- {label}/traces ---")
    if ds is None:
        log("  not found")
        return
    if ds.ndim != 2:
        log(f"  WARNING: expected 2-D [traces x samples], got shape {ds.shape}")
        summary[label] = {"traces_shape": list(ds.shape)}
        return
    n, length = ds.shape
    log(f"  number of traces      : {n:,}")
    log(f"  samples per trace     : {length:,}")
    log(f"  dtype                 : {ds.dtype}")
    k = min(n, n_preview)
    x = np.asarray(ds[:k]).astype(np.float64)
    log(f"  first {k:,} traces       : min={x.min():.4g}  max={x.max():.4g}  "
        f"mean={x.mean():.4g}  std={x.std():.4g}")
    nan = int(np.isnan(x).sum())
    log(f"  NaN / inf values      : {nan + int(np.isinf(x).sum())}")
    const = int((x.std(axis=1) == 0).sum())
    log(f"  flat (constant) traces: {const}  (should be 0)")
    if np.issubdtype(ds.dtype, np.integer):
        info = np.iinfo(ds.dtype)
        clip = float(((x <= info.min) | (x >= info.max)).mean())
        log(f"  clipped samples       : {clip * 100:.3f}% hit the dtype limits "
            f"[{info.min}, {info.max}]  (high values = scope range too small)")
    summary[label] = {
        "n_traces": int(n), "samples_per_trace": int(length), "dtype": str(ds.dtype),
        "preview_min": float(x.min()), "preview_max": float(x.max()),
        "preview_mean": float(x.mean()), "preview_std": float(x.std()),
    }
    log()


# ----------------------------------------------------------------------------
# inputs
# ----------------------------------------------------------------------------
def analyse_inputs(label, ds, summary, sample_rows=20000, chunk_rows=5000):
    log(f"--- {label}/inputs ---")
    if ds is None:
        log("  not found")
        log()
        return
    if ds.ndim == 1:
        width = ds.shape[0]
        log(f"  single input vector of {width} bytes (same for every trace in this set)")
        summary.setdefault(label, {})["input_width"] = int(width)
        log()
        return
    if ds.ndim != 2:
        log(f"  WARNING: unexpected shape {ds.shape}")
        log()
        return
    n, width = ds.shape
    log(f"  shape: {n:,} traces x {width} bytes   dtype={ds.dtype}")
    sample = np.asarray(ds[:min(n, sample_rows)])
    varying = np.where((sample != sample[0]).any(axis=0))[0]
    log(f"  byte positions that change between traces (first {len(sample):,} rows): {to_ranges(varying)}")
    entry = summary.setdefault(label, {})
    entry["input_width"] = int(width)
    entry["varying_bytes"] = to_ranges(varying)

    if width == KEM512_WIDTH and n > 1:
        log("  ML-KEM-512 byte map detected (2432 bytes). Per-field check over ALL traces:")
        entry["fields"] = {}
        for name, (a, b) in KEM512_RANGES.items():
            seen = set()
            for i in range(0, n, chunk_rows):
                block = np.asarray(ds[i:i + chunk_rows, a:b])
                for row in block:
                    seen.add(hash(row.tobytes()))
            uniq = len(seen)
            verdict = "CONSTANT in every trace" if uniq == 1 else f"{uniq:,} distinct values"
            log(f"    {name:<11} bytes {a}-{b - 1:<5} -> {verdict}")
            entry["fields"][name] = {"bytes": f"{a}-{b - 1}", "distinct_values": uniq}
    else:
        log(f"  (width is {width}, not 2432: the ML-KEM-512 byte map was not applied; "
            "compare with the byte ranges on the Zenodo page)")
    log()


# ----------------------------------------------------------------------------
# figures
# ----------------------------------------------------------------------------
def mean_trace(ds, rows=2000):
    k = min(ds.shape[0], rows)
    return np.asarray(ds[:k]).astype(np.float64).mean(axis=0)


def overview_figure(sets, out_dir, stem, spc):
    fig, axes = plt.subplots(3, 1, figsize=(10, 9))
    colors = {"fixed": "tab:blue", "random": "tab:orange"}

    ax = axes[0]
    for label, d in sets.items():
        if d["traces"] is None or d["traces"].ndim != 2:
            continue
        m = mean_trace(d["traces"])
        step = max(1, len(m) // 20000)
        ax.plot(np.arange(0, len(m), step), m[::step], lw=0.6, color=colors[label], label=f"{label} (mean of first 2000)")
    ax.set_title("Mean power trace")
    ax.set_xlabel(f"sample index  (1 clock cycle = {spc} samples)")
    ax.set_ylabel("amplitude")
    ax.legend()

    ax = axes[1]
    d = sets.get("fixed") or sets.get("random")
    if d and d["traces"] is not None and d["traces"].ndim == 2:
        k = min(5, d["traces"].shape[0])
        x = np.asarray(d["traces"][:k, :min(3000, d["traces"].shape[1])]).astype(np.float64)
        for i in range(k):
            ax.plot(x[i], lw=0.6, label=f"trace {i}")
        ax.set_title("First 5 raw traces, first 3000 samples")
        ax.set_xlabel("sample index")
        ax.legend(ncol=5, fontsize=8)

    ax = axes[2]
    for label, d in sets.items():
        if d["traces"] is None or d["traces"].ndim != 2:
            continue
        x = np.asarray(d["traces"][:min(200, d["traces"].shape[0])]).ravel().astype(np.float64)
        ax.hist(x, bins=100, alpha=0.5, color=colors[label], label=label)
    ax.set_title("Histogram of sample values (first 200 traces)")
    ax.set_xlabel("value")
    ax.legend()

    fig.tight_layout()
    path = os.path.join(out_dir, f"{stem}_overview.png")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    log(f"saved figure: {path}")


# ----------------------------------------------------------------------------
# streaming TVLA preview (Welch t-test, fixed vs random)
# ----------------------------------------------------------------------------
class Moments:
    """Running mean / variance over rows (Chan et al. parallel update). Memory = O(samples)."""

    def __init__(self, length):
        self.n = 0
        self.mean = np.zeros(length)
        self.m2 = np.zeros(length)

    def update(self, x):
        k = x.shape[0]
        if k == 0:
            return
        bm = x.mean(axis=0)
        bm2 = ((x - bm) ** 2).sum(axis=0)
        delta = bm - self.mean
        tot = self.n + k
        self.mean += delta * k / tot
        self.m2 += bm2 + delta ** 2 * self.n * k / tot
        self.n = tot

    def var(self):
        return self.m2 / max(self.n - 1, 1)


def collect_moments(ds, max_traces):
    n, length = ds.shape
    limit = n if max_traces is None else min(n, max_traces)
    mo = Moments(length)
    step = auto_chunk(length)
    for i in range(0, limit, step):
        j = min(limit, i + step)
        mo.update(np.asarray(ds[i:j]).astype(np.float64))
    return mo


def run_tvla(sets, out_dir, stem, spc, max_traces, summary):
    log("=" * 78)
    log("TVLA PREVIEW  (fixed vs random, Welch t-test per sample)")
    log("=" * 78)
    if "fixed" not in sets or "random" not in sets:
        log("  need both 'fixed' and 'random' sets; skipping")
        return
    a, b = sets["fixed"]["traces"], sets["random"]["traces"]
    if a is None or b is None or a.ndim != 2 or b.ndim != 2:
        log("  traces missing or not 2-D; skipping")
        return
    if a.shape[1] != b.shape[1]:
        log(f"  fixed has {a.shape[1]} samples but random has {b.shape[1]}; cannot compare, skipping")
        return
    log("  reading traces in chunks (this can take a while for big files)...")
    m1 = collect_moments(a, max_traces)
    m0 = collect_moments(b, max_traces)
    with np.errstate(divide="ignore", invalid="ignore"):
        denom = np.sqrt(m1.var() / m1.n + m0.var() / m0.n)
        t = (m1.mean - m0.mean) / denom
    t = np.where(np.isfinite(t), t, 0.0)
    absmax_idx = int(np.argmax(np.abs(t)))
    n_leak = int((np.abs(t) > TVLA_THRESHOLD).sum())
    log(f"  traces used           : fixed={m1.n:,}  random={m0.n:,}")
    log(f"  max |t|               : {np.abs(t).max():.2f} at sample {absmax_idx} (clock cycle ~{absmax_idx // spc})")
    log(f"  samples with |t|>{TVLA_THRESHOLD}  : {n_leak:,} of {len(t):,} ({100 * n_leak / len(t):.2f}%)")
    log("  NOTE: this is only a preview. Week 2 does it properly per sub-module with plots.")
    summary["tvla_preview"] = {
        "n_fixed": int(m1.n), "n_random": int(m0.n), "max_abs_t": float(np.abs(t).max()),
        "argmax_sample": absmax_idx, "n_samples_above_threshold": n_leak,
    }
    np.save(os.path.join(out_dir, f"{stem}_tvla_t.npy"), t)

    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(t, lw=0.6)
    ax.axhline(TVLA_THRESHOLD, color="r", ls="--", lw=0.8)
    ax.axhline(-TVLA_THRESHOLD, color="r", ls="--", lw=0.8)
    ax.set_title("TVLA preview: Welch t-statistic per sample (threshold = +/-4.5)")
    ax.set_xlabel(f"sample index (1 clock cycle = {spc} samples)")
    ax.set_ylabel("t")
    fig.tight_layout()
    path = os.path.join(out_dir, f"{stem}_tvla.png")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    log(f"saved figure: {path}")
    log()


# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", help="path to an .h5 file from the Zenodo record")
    ap.add_argument("--out", default=None, help="output folder (default: out_<filename>)")
    ap.add_argument("--md5", default=None, help="expected MD5 from the Zenodo page; verify the download")
    ap.add_argument("--n-preview", type=int, default=2000, help="traces used for quick statistics (default 2000)")
    ap.add_argument("--spc", type=int, default=10, help="samples per clock cycle (dataset note says 10)")
    ap.add_argument("--tvla", action="store_true", help="also run the streaming fixed-vs-random t-test preview")
    ap.add_argument("--max-tvla", type=int, default=None, help="cap traces per set for the t-test (faster)")
    args = ap.parse_args()

    if not os.path.isfile(args.path):
        sys.exit(f"File not found: {args.path}")
    stem = os.path.splitext(os.path.basename(args.path))[0]
    out_dir = args.out or f"results/out_{stem}"
    os.makedirs(out_dir, exist_ok=True)

    summary = {"file": os.path.basename(args.path), "file_bytes": os.path.getsize(args.path)}
    log(f"File : {args.path}")
    log(f"Size : {human_bytes(summary['file_bytes'])}")

    if args.md5:
        log("Computing MD5 (can take a minute for big files)...")
        got = md5sum(args.path)
        ok = got.lower() == args.md5.lower()
        log(f"MD5  : {got}  ->  {'MATCHES the Zenodo value' if ok else 'DOES NOT MATCH (download again!)'}")
        summary["md5"] = got
        summary["md5_ok"] = ok
    log()

    with h5py.File(args.path, "r") as f:
        describe_tree(f, summary)
        print_settings(f, summary)
        sets = open_sets(f)
        if not sets:
            log("No 'fixed' or 'random' group found. Check the tree above for the real layout.")
        log("=" * 78)
        log("TRACE SETS")
        log("=" * 78)
        for label, d in sets.items():
            trace_stats(label, d["traces"], args.n_preview, summary)
        log("=" * 78)
        log("INPUT BYTES")
        log("=" * 78)
        for label, d in sets.items():
            analyse_inputs(label, d["inputs"], summary)
        if sets:
            overview_figure(sets, out_dir, stem, args.spc)
        if args.tvla:
            run_tvla(sets, out_dir, stem, args.spc, args.max_tvla, summary)

    with open(os.path.join(out_dir, "summary.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LINES))
    with open(os.path.join(out_dir, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, default=to_py)
    log(f"\nSaved summary.txt and summary.json in: {out_dir}")


if __name__ == "__main__":
    main()

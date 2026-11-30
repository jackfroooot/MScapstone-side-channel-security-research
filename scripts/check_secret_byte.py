#!/usr/bin/env python3
"""
check_secret_byte.py -- confirms, for ONE HDF5 file, which input bytes are
held constant within the fixed group and which vary within the random group.

Why this matters: the "fixed vs random" TVLA design in this dataset fixes
only the secret vector s (bytes 0-767 of the ML-KEM-512 secret key encoding)
in the fixed group; the embedded public key, hash, ciphertext, and shared
key vary in BOTH groups. Confirming this on every file (not just the full
design file) decides how sca_attacks.py must build its labels:
  - If a byte/column is constant in 'fixed' and varies in 'random' -> it is
    a usable secret target: profile on 'random' (known, varying label),
    attack on 'fixed' (same unknown value repeated across many traces).
  - If nothing is constant in 'fixed', this file cannot support a
    multi-trace key-recovery attack the way RQ2/RQ3 assume, and that must
    be reported as a limitation for that sub-module.

Usage:
  python check_secret_byte.py --file sec_decoder_unprotected.h5
  python check_secret_byte.py --file ml-kem-512_unprotected.h5 --rows 10000
"""
import argparse
import h5py
import numpy as np


def find_input_datasets(f):
    found = {}
    def visit(name, obj):
        if isinstance(obj, h5py.Dataset) and "input" in name.lower() and "trace" not in name.lower():
            found[name] = obj
    f.visititems(visit)
    out = {}
    for g in ("fixed", "random"):
        cands = [p for p in found if g in p.lower()]
        if cands:
            out[g] = sorted(cands, key=len)[0]
    return out


def per_column_report(x, label):
    """x: (n, width) uint8 array (or (width,) if only one row stored)."""
    x = np.atleast_2d(x)
    n, w = x.shape
    const_cols = np.all(x == x[0], axis=0)
    n_const = int(const_cols.sum())
    print(f"  {label}: {n} rows x {w} bytes. "
          f"{n_const} of {w} byte columns are CONSTANT across all rows; "
          f"{w - n_const} VARY.")
    if n_const and n_const < w:
        # report contiguous constant / varying runs, like the original inspector did
        runs = []
        start = 0
        state = const_cols[0]
        for i in range(1, w):
            if const_cols[i] != state:
                runs.append((start, i - 1, "constant" if state else "varying"))
                start = i
                state = const_cols[i]
        runs.append((start, w - 1, "constant" if state else "varying"))
        print("    byte ranges:")
        for a, b, s in runs:
            print(f"      {a}-{b}  ({s})")
    return const_cols


def hamming_weight_summary(x, const_cols):
    """For the varying columns, show how many distinct byte values and their
    Hamming-weight spread look like -- a quick sanity check that a column is
    usable as a classification label (roughly uniform over 0-255, or at
    least over several Hamming weights)."""
    x = np.atleast_2d(x)
    varying = np.where(~const_cols)[0]
    if varying.size == 0:
        print("    (no varying columns to summarize)")
        return
    col = varying[0]
    vals = x[:, col]
    hw = np.array([bin(int(v)).count("1") for v in vals])
    uniq = len(np.unique(vals))
    print(f"    First varying column (byte {col}): {uniq} distinct values out of "
          f"{len(vals)} rows; Hamming weight range {hw.min()}-{hw.max()}, "
          f"mean {hw.mean():.2f} (ideal mean for a random byte is 4.00).")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--rows", type=int, default=10000, help="max rows to read per group")
    a = ap.parse_args()

    with h5py.File(a.file, "r") as f:
        inputs = find_input_datasets(f)
        if "fixed" not in inputs or "random" not in inputs:
            raise SystemExit(f"Could not find both a 'fixed' and a 'random' input "
                              f"dataset in {a.file}. Found: {inputs}. "
                              f"Edit find_input_datasets() if the names differ.")
        print(f"File: {a.file}")
        results = {}
        shapes = {}
        for g, path in inputs.items():
            ds = f[path]
            if ds.ndim > 1:
                n = ds.shape[0]
                x = np.asarray(ds[: min(n, a.rows)])
            else:
                # A 1-D dataset (shape (W,)) is ONE shared row of W bytes,
                # reused for every trace in this group -- not W separate
                # 1-byte rows. Read it whole and treat it as a (1, W) row.
                x = np.asarray(ds[()])[None, :]
                print(f"  Note: '{g}' input is stored as a single shared row of "
                      f"{x.shape[1]} bytes, reused for every trace in this group.")
            shapes[g] = x.shape[1]
            const_cols = per_column_report(x, g)
            hamming_weight_summary(x, const_cols)
            results[g] = const_cols

        if "fixed" in results and "random" in results:
            fc, rc = results["fixed"], results["random"]
            if shapes["fixed"] == shapes["random"]:
                usable = fc & ~rc  # constant in fixed, varying in random
                print(f"\n  SUMMARY: {int(usable.sum())} of {fc.size} byte columns are "
                      f"constant in 'fixed' AND vary in 'random'.")
                if usable.any():
                    cols = np.where(usable)[0]
                    print(f"  These are usable attack targets for sca_attacks.py "
                          f"(example --target-byte {cols[0]}). "
                          f"Full usable range: {cols.min()}-{cols.max()} "
                          f"({'contiguous' if (cols.max()-cols.min()+1)==len(cols) else 'NOT contiguous, see list'}).")
                else:
                    print("  WARNING: no byte is both constant-in-fixed and "
                          "varying-in-random. A multi-trace key-recovery attack "
                          "(RQ2/RQ3 as planned) is not directly supported by this "
                          "file's input layout -- report this as a limitation.")
            else:
                print("\n  NOTE: fixed and random inputs have different byte widths "
                      f"({shapes['fixed']} vs {shapes['random']}), so columns cannot be "
                      "compared directly. Inspect structure.txt for this file by hand.")


if __name__ == "__main__":
    main()

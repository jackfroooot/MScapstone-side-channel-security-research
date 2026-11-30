#!/usr/bin/env python3
"""
label_explorer.py -- which leakage label actually matches what the hardware computes?

For each candidate label, computes the first-order SNR curve on the random group
(var of class means / mean of class variances) and compares its maximum with the
maximum SNR obtained from shuffled labels (null). ratio = max SNR / null max SNR;
ratio well above 1 (and p < 0.05) means the label explains real variation in power.

Labels follow the FIPS 203 bit order (BytesToBits: least significant bit first).
  byte_hw:b      Hamming weight of input byte b (the label used in sca_attacks.py)
  coef12_hw:j    HW of the j-th 12-bit coefficient (ByteDecode12), offset by --coef-offset bytes
  coef12_hd:j    (comparison block) Hamming distance between coefficient j of bytes 0-11
                 and coefficient j of bytes 12-23
  cbd:j          (CBD sampler, eta=3) coefficient j = HW(bits 6j..6j+2) - HW(bits 6j+3..6j+5), -3..3
  cbd_modq_hw:j  HW of that coefficient stored mod q = 3329 in 12 bits

Usage: python scripts\\label_explorer.py --file dataset\\sec_sample_cbd_unprotected.h5 --labels cbd:0 cbd:1 byte_hw:0
"""
import argparse, os
import numpy as np
import h5py

Q = 3329
HW = np.vectorize(lambda v: bin(int(v)).count("1"))


def bits(inp):
    return np.unpackbits(inp, axis=1, bitorder="little").astype(np.int64)


def coef12(inp, j, offset=0):
    b = bits(inp[:, offset:])
    w = 1 << np.arange(12)
    return (b[:, 12 * j:12 * j + 12] * w).sum(1)


def make_label(spec, inp, coef_offset):
    kind, j = spec.split(":")
    j = int(j)
    if kind == "byte_hw":
        return HW(inp[:, j])
    if kind == "coef12_hw":
        return HW(coef12(inp, j, coef_offset))
    if kind == "coef12_hd":
        return HW(np.bitwise_xor(coef12(inp, j, 0), coef12(inp, j, 12)))
    if kind in ("cbd", "cbd_modq_hw"):
        b = bits(inp)
        c = b[:, 6 * j:6 * j + 3].sum(1) - b[:, 6 * j + 3:6 * j + 6].sum(1)
        return c + 3 if kind == "cbd" else HW(np.mod(c, Q))
    raise ValueError(spec)


def snr_max(X, y):
    classes = [c for c in np.unique(y) if (y == c).sum() > 5]
    means = np.stack([X[y == c].mean(0) for c in classes])
    vars_ = np.stack([X[y == c].var(0) for c in classes])
    w = np.array([(y == c).sum() for c in classes], float)
    snr = means.var(0) / (np.average(vars_, axis=0, weights=w) + 1e-12)
    return float(snr.max()), int(snr.argmax())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--labels", nargs="+", required=True)
    ap.add_argument("--n", type=int, default=10000)
    ap.add_argument("--coef-offset", type=int, default=0)
    ap.add_argument("--perms", type=int, default=20)
    a = ap.parse_args()
    with h5py.File(a.file, "r") as f:
        n = min(a.n, f["random/traces"].shape[0])
        X = np.asarray(f["random/traces"][:n]).astype(np.float32)
        inp = np.asarray(f["random/inputs"][:n])
    print(f"{os.path.basename(a.file)}: {n:,} random traces, {X.shape[1]:,} samples")
    print(f"  {'label':16s} {'classes':>7s} {'max SNR':>9s} {'at sample':>9s} {'null max':>9s} {'ratio':>6s} {'p':>6s}")
    rng = np.random.default_rng(0)
    for spec in a.labels:
        y = make_label(spec, inp, a.coef_offset)
        s, at = snr_max(X, y)
        null = np.array([snr_max(X, rng.permutation(y))[0] for _ in range(a.perms)])
        p = (1 + (null >= s).sum()) / (1 + a.perms)
        print(f"  {spec:16s} {len(np.unique(y)):7d} {s:9.4f} {at:9d} {null.mean():9.4f} {s / null.mean():6.1f} {p:6.3f}")


if __name__ == "__main__":
    main()

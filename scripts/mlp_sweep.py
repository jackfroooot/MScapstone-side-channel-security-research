#!/usr/bin/env python3
"""MLP configuration sweep and profiling-size learning curve (faculty feedback: 'try a few MLP configs').

Same protocol as the main study (run_setup/scripts/profiled_eval.py): random group only, fixed-seed 80/20
split, label = Hamming weight of one target byte, 40 points of interest (20 by 1st-order + 20 by 2nd-order
SNR) chosen on the profiling set only, StandardScaler fitted on the profiling set only. Every MLP config is
trained with 3 seeds and compared against the pooled-covariance template (LDA) on the SAME test traces.

Outputs: mlp_sweep_summary.json (per block, per config, per seed) and learning_curve rows.
Usage:  python mlp_sweep.py --data <folder with *.h5> --out <folder> [--files ...]
"""
import argparse, json, os, time, warnings
import numpy as np
import h5py
from scipy import stats
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import balanced_accuracy_score
from sklearn.exceptions import ConvergenceWarning

warnings.filterwarnings("ignore", category=ConvergenceWarning)
K = 9
HW = np.array([bin(v).count("1") for v in range(256)])
SEED = 0
DEFAULT_FILES = [("Decoder", "sec_decoder_unprotected.h5", 0),
                 ("CBD sampler", "sec_sample_cbd_unprotected.h5", 0),
                 ("Comparison", "sec_decompressed_comparison_unprotected.h5", 12)]
CONFIGS = [  # name, kwargs for MLPClassifier
    ("A (64)", dict(hidden_layer_sizes=(64,))),
    ("B (128,64) baseline", dict(hidden_layer_sizes=(128, 64))),
    ("C (256,128)", dict(hidden_layer_sizes=(256, 128))),
    ("D (512,256,128)", dict(hidden_layer_sizes=(512, 256, 128))),
    ("E (128,64) L2=1e-2", dict(hidden_layer_sizes=(128, 64), alpha=1e-2)),
    ("F (128,64) tanh", dict(hidden_layer_sizes=(128, 64), activation="tanh")),
    ("G (256,128) lr=1e-4", dict(hidden_layer_sizes=(256, 128), learning_rate_init=1e-4, max_iter=500)),
]
SEEDS = [0, 1, 2]


def snr(x, y):
    """1st- and 2nd-order SNR per sample (profiling traces only)."""
    cls = [c for c in range(K) if (y == c).sum() > 1]
    w = np.array([(y == c).mean() for c in cls]); w = w / w.sum()
    mu = x.mean(0)
    m1 = np.array([x[y == c].mean(0) for c in cls]); v1 = np.array([x[y == c].var(0) for c in cls])
    s1 = m1.var(0) / ((w[:, None] * v1).sum(0) + 1e-12)
    x2 = (x - mu) ** 2
    m2 = np.array([x2[y == c].mean(0) for c in cls]); v2 = np.array([x2[y == c].var(0) for c in cls])
    s2 = m2.var(0) / ((w[:, None] * v2).sum(0) + 1e-12)
    return s1, s2, mu


def entropy_bits(y):
    p = np.bincount(y, minlength=K) / len(y); p = p[p > 0]
    return float(-(p * np.log2(p)).sum())


def evaluate(model, Xtr, ytr, Xte, yte, h, rng):
    t0 = time.time()
    model.fit(Xtr, ytr)
    lp = np.full((len(Xte), K), -50.0)
    lp[:, model.classes_] = model.predict_log_proba(Xte)
    pred = lp.argmax(1)
    correct = pred == yte
    per = h + lp[np.arange(len(yte)), yte] / np.log(2)
    boots = [per[rng.integers(0, len(per), len(per))].mean() for _ in range(500)]
    base = float((yte == np.bincount(ytr, minlength=K).argmax()).mean())
    return dict(accuracy=float(correct.mean()), majority_baseline=base,
                balanced_accuracy=float(balanced_accuracy_score(yte, pred)),
                pi=float(per.mean()), pi_ci95=[float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))],
                epochs=int(getattr(model, "n_iter_", 0)), fit_s=round(time.time() - t0, 2)), correct


def mcnemar(c1, c2):
    b, c = int((c1 & ~c2).sum()), int((~c1 & c2).sum())
    p = 1.0 if b + c == 0 else float(stats.binomtest(b, b + c, 0.5).pvalue)
    return dict(template_only=b, mlp_only=c, p_value=p)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--n-random", type=int, default=10000)
    ap.add_argument("--files", nargs="*", help="name=file.h5:byte entries; default = 3 unprotected components")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    files = DEFAULT_FILES
    if a.files:
        files = []
        for spec in a.files:
            nm, rest = spec.split("=")
            fn, b = rest.rsplit(":", 1)
            files.append((nm, fn, int(b)))
    summary = {}
    for name, fn, byte in files:
        with h5py.File(os.path.join(a.data, fn), "r") as f:
            n = min(a.n_random, f["random/traces"].shape[0])
            Xraw = np.asarray(f["random/traces"][:n], dtype=np.float64)
            inp = f["random/inputs"] if "random/inputs" in f else f["random/input"]
            y = HW[np.asarray(inp[:n, byte])]
        rng = np.random.default_rng(SEED)
        test = np.zeros(n, bool); test[rng.permutation(n)[: n // 5]] = True
        tr = ~test
        s1, s2, mu = snr(Xraw[tr], y[tr])
        p1 = np.argsort(-s1)[:20]
        p2 = [i for i in np.argsort(-s2) if i not in set(p1)][:20]
        poi = np.concatenate([p1, np.array(p2, int)])
        X = Xraw[:, poi].copy()
        X[:, 20:] = (X[:, 20:] - mu[poi][20:]) ** 2
        sc = StandardScaler().fit(X[tr])
        Xtr, Xte, ytr, yte = sc.transform(X[tr]), sc.transform(X[test]), y[tr], y[test]
        h = entropy_bits(ytr)
        r_t, c_t = evaluate(LinearDiscriminantAnalysis(), Xtr, ytr, Xte, yte, h, np.random.default_rng(1))
        print(f"\n{name} (byte {byte}): template acc {r_t['accuracy']:.3f} base {r_t['majority_baseline']:.3f} "
              f"PI {r_t['pi']:+.3f}", flush=True)
        rows = []
        for cname, kw in CONFIGS:
            for sd in SEEDS:
                params = dict(max_iter=200, early_stopping=True, validation_fraction=0.1, random_state=sd)
                params.update(kw)
                r, c = evaluate(MLPClassifier(**params), Xtr, ytr, Xte, yte, h, np.random.default_rng(1))
                r.update(config=cname, seed=sd, mcnemar_vs_template=mcnemar(c_t, c))
                rows.append(r)
                print(f"  {cname:22s} seed {sd}: acc {r['accuracy']:.3f}  PI {r['pi']:+.3f} "
                      f"[{r['pi_ci95'][0]:+.3f},{r['pi_ci95'][1]:+.3f}]  ep {r['epochs']:3d}  "
                      f"McN p {r['mcnemar_vs_template']['p_value']:.3f}", flush=True)
        # learning curve: profiling size (template, baseline MLP, largest MLP)
        lc = []
        tr_idx = np.where(tr)[0]
        for m in (1000, 2000, 4000, len(tr_idx)):
            sub = np.random.default_rng(7).choice(len(tr_idx), m, replace=False)
            for lab, model in (("Template", LinearDiscriminantAnalysis()),
                               ("MLP B (128,64)", MLPClassifier(hidden_layer_sizes=(128, 64), max_iter=200,
                                                               early_stopping=True, random_state=0)),
                               ("MLP D (512,256,128)", MLPClassifier(hidden_layer_sizes=(512, 256, 128), max_iter=200,
                                                                    early_stopping=True, random_state=0))):
                r, _ = evaluate(model, Xtr[sub], ytr[sub], Xte, yte, h, np.random.default_rng(1))
                lc.append(dict(n_profiling=int(m), model=lab, accuracy=r["accuracy"], pi=r["pi"]))
            print(f"  learning curve n={m}: " + ", ".join(f"{x['model']} PI {x['pi']:+.3f}" for x in lc[-3:]), flush=True)
        summary[name] = dict(file=fn, target_byte=byte, n_profiling=int(tr.sum()), n_test=int(test.sum()),
                             template=r_t, mlp_runs=rows, learning_curve=lc)
    with open(os.path.join(a.out, "mlp_sweep_summary.json"), "w") as fh:
        json.dump(summary, fh, indent=2)
    print("saved", a.out)


if __name__ == "__main__":
    main()

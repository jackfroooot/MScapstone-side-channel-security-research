"""Training vs. test accuracy for Template, MLP B and MLP D (same split and POIs as mlp_sweep.py).
Usage: python scripts/train_test_accuracy.py --data dataset --out results/train_test_accuracy
"""
import os, sys, json, argparse, numpy as np, h5py
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mlp_sweep as M
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler

ap = argparse.ArgumentParser(); ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
out = {}
for name, fn, byte in M.DEFAULT_FILES:
    with h5py.File(os.path.join(a.data, fn), "r") as f:
        n = min(10000, f["random/traces"].shape[0])
        Xraw = np.asarray(f["random/traces"][:n], dtype=np.float64)
        inp = f["random/inputs"] if "random/inputs" in f else f["random/input"]
        y = M.HW[np.asarray(inp[:n, byte])]
    rng = np.random.default_rng(M.SEED)
    test = np.zeros(n, bool); test[rng.permutation(n)[: n // 5]] = True
    tr = ~test
    s1, s2, mu = M.snr(Xraw[tr], y[tr])
    p1 = np.argsort(-s1)[:20]
    p2 = [i for i in np.argsort(-s2) if i not in set(p1)][:20]
    poi = np.concatenate([p1, np.array(p2, int)])
    X = Xraw[:, poi].copy(); X[:, 20:] = (X[:, 20:] - mu[poi][20:]) ** 2
    sc = StandardScaler().fit(X[tr])
    Xtr, Xte, ytr, yte = sc.transform(X[tr]), sc.transform(X[test]), y[tr], y[test]
    maj = np.bincount(ytr, minlength=9).argmax()
    res = {"baseline_train": float((ytr == maj).mean()), "baseline_test": float((yte == maj).mean())}
    for lab, mdl in (("Template", LinearDiscriminantAnalysis()),
                     ("MLP B", MLPClassifier(hidden_layer_sizes=(128, 64), max_iter=200, early_stopping=True, validation_fraction=0.1, random_state=0)),
                     ("MLP D", MLPClassifier(hidden_layer_sizes=(512, 256, 128), max_iter=200, early_stopping=True, validation_fraction=0.1, random_state=0))):
        mdl.fit(Xtr, ytr)
        res[lab] = {"train": float((mdl.predict(Xtr) == ytr).mean()), "test": float((mdl.predict(Xte) == yte).mean())}
    out[name] = res; print(name, json.dumps(res), flush=True)
json.dump(out, open(os.path.join(a.out, "train_test_accuracy.json"), "w"), indent=1)

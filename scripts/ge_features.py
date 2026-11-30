"""Guessing entropy (mean rank of true HW class) for the final models + feature-set ablation for the template.
Usage: python scripts/ge_features.py --data dataset --out results/ge_features
"""
import sys, os, json, argparse, numpy as np, h5py
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mlp_sweep as M
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
ap = argparse.ArgumentParser(); ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
out = {}
def scores(model, Xtr, ytr, Xte, yte, h):
    model.fit(Xtr, ytr)
    lp = np.full((len(Xte), 9), -50.0); lp[:, model.classes_] = model.predict_log_proba(Xte)
    rank = (lp > lp[np.arange(len(yte)), yte][:, None]).sum(1) + 1
    pi = float((h + lp[np.arange(len(yte)), yte] / np.log(2)).mean())
    return dict(ge=float(rank.mean()), sr=float((rank == 1).mean()), pi=pi)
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
    p2 = np.array([i for i in np.argsort(-s2) if i not in set(p1)][:20], int)
    X1 = Xraw[:, p1]; X2 = (Xraw[:, p2] - mu[p2]) ** 2
    sets = {"1st-order POIs (20)": X1, "2nd-order POIs (20)": X2, "Both (40)": np.hstack([X1, X2]),
            "Raw values at all 40 POIs (no squaring)": Xraw[:, np.concatenate([p1, p2])]}
    h = M.entropy_bits(y[tr]); res = {"max_snr_1st": float(s1.max()), "max_snr_2nd": float(s2.max()),
         "poi_cycles_1st": sorted(set(int(i)//10 for i in p1))[:8]}
    for k, X in sets.items():
        sc = StandardScaler().fit(X[tr]); Xtr, Xte = sc.transform(X[tr]), sc.transform(X[test])
        res["template " + k] = scores(LinearDiscriminantAnalysis(), Xtr, y[tr], Xte, y[test], h)
    sc = StandardScaler().fit(sets["Both (40)"][tr]); Xtr, Xte = sc.transform(sets["Both (40)"][tr]), sc.transform(sets["Both (40)"][test])
    res["MLP B Both (40)"] = scores(MLPClassifier(hidden_layer_sizes=(128, 64), max_iter=200, early_stopping=True, validation_fraction=0.1, random_state=0), Xtr, y[tr], Xte, y[test], h)
    # GE of a no-skill guesser that ranks classes by prior frequency
    prior = np.bincount(y[tr], minlength=9); order = np.argsort(-prior); rk = np.empty(9, int); rk[order] = np.arange(1, 10)
    res["prior ranking"] = dict(ge=float(rk[y[test]].mean()), sr=float((rk[y[test]] == 1).mean()), pi=0.0)
    out[name] = res; print(name, json.dumps(res))
json.dump(out, open(os.path.join(a.out, "ge_features.json"), "w"), indent=1)

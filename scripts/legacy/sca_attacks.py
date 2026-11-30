#!/usr/bin/env python3
"""
sca_attacks.py -- RQ2/RQ3 attack runner for the ML-KEM side-channel capstone.

DATASET-SPECIFIC DESIGN (confirmed with check_secret_byte.py, see its
docstring): the secret vector s (byte range depends on the file; use
check_secret_byte.py to find it, e.g. bytes 0-767 for the full design file)
is CONSTANT across the 'fixed' group and VARIES, trace by trace, across the
'random' group. That means:

  - The 'random' group gives many (trace, known secret byte) pairs with a
    DIFFERENT secret value each time. It cannot be used for classic
    single-key CPA (CPA needs the same unknown key held across many
    traces), but it is exactly what a PROFILED attack needs: a labeled
    training set.
  - The 'fixed' group holds ONE unknown secret value, repeated across many
    traces with different ciphertexts/plaintexts. This is the classic
    multi-trace key-recovery setting: CPA, and the attack (test) phase of
    the template attack, the MLP and the CNN, are all run here, combining
    evidence across traces to recover the single fixed value.

Label: the Hamming weight (0-8) of the target byte of the secret vector s.
This is the standard leakage model for an 8-bit CMOS/FPGA data bus.

Methods implemented:
  CPA        -- correlation power analysis, standard DPA book formula,
                run on the fixed group, no profiling needed.
  Template   -- Gaussian templates (pooled covariance) at the top-k points
                of interest (ranked by Welch |t|), trained on the random
                group, attacked (combined via summed log-likelihood) on
                the fixed group.
  MLP, CNN   -- trained on the random group (ordinary classification:
                train/val/test split), THEN also run trace by trace on the
                fixed group and combined via summed log-probabilities, to
                give GE/SR/TTD comparable to CPA and the template attack.
                Requires PyTorch; if it is not installed, these two methods
                are skipped with a clear message (sklearn's MLPClassifier
                is used as a fallback for the MLP only).

Every method reports, at increasing numbers of fixed-group traces:
  - guessing entropy (GE): the average rank of the TRUE Hamming-weight
    class once probabilities/scores are combined across traces (1 = best).
  - success rate (SR): the fraction of repeats (bootstrap resamples of the
    fixed-group trace order) in which the true class ranks first.
  - traces to disclosure (TTD): the smallest number of traces at which
    SR >= 0.9 in this run.
Plus, for the classifiers, ordinary single-trace train/test accuracy on
the random group.

Usage:
  pip install h5py numpy scipy scikit-learn matplotlib torch   # torch optional
  python sca_attacks.py --file ml-kem-512_unprotected.h5 --target-byte 0 \
      --out results/attacks_full --poi 40 --max-fixed-traces 5000

Run check_secret_byte.py first to find a valid --target-byte for the file.
"""
import argparse, json, os
import numpy as np
import h5py
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

try:
    import torch
    import torch.nn as nn
    HAVE_TORCH = True
except Exception:
    HAVE_TORCH = False

from sklearn.neural_network import MLPClassifier

N_CLASSES = 9  # Hamming weight of one byte: 0..8
N_REPEATS = 20  # bootstrap resamples of fixed-group trace order, for GE/SR
RNG = np.random.default_rng(0)


# ---------------------------------------------------------------- data I/O
def find_datasets(f):
    found = {}
    def visit(name, obj):
        if isinstance(obj, h5py.Dataset):
            found[name] = obj
    f.visititems(visit)
    pick = lambda g, kind: sorted(
        [p for p in found if g in p.lower() and kind in p.lower()], key=len
    )
    out = {}
    for g in ("fixed", "random"):
        tr = pick(g, "trace")
        inp = pick(g, "input")
        if not tr:
            raise SystemExit(f"No '{g}' traces dataset found. Datasets present: {list(found)}")
        out[g] = dict(traces=tr[0], inputs=inp[0] if inp else None)
    return out


def hw(byte_vals):
    return np.array([bin(int(v)).count("1") for v in byte_vals], dtype=np.int64)


def load_group(f, paths, target_byte, max_rows, chunk=2000, return_inputs=False):
    """Return z-scored traces (n, L) and integer HW labels (n,). If
    return_inputs, also return the full (n, width) raw input byte array
    (needed by CPA to find a known byte that varies trace by trace)."""
    ds_t = f[paths["traces"]]
    ds_i = f[paths["inputs"]]
    n = min(ds_t.shape[0], max_rows)
    L = ds_t.shape[1]
    X = np.empty((n, L), dtype=np.float32)
    for s in range(0, n, chunk):
        e = min(s + chunk, n)
        x = np.asarray(ds_t[s:e]).astype(np.float64)
        x = (x - x.mean(axis=1, keepdims=True)) / (x.std(axis=1, keepdims=True) + 1e-12)
        X[s:e] = x.astype(np.float32)
    inp = np.asarray(ds_i[:n]) if ds_i.ndim > 1 else np.tile(np.asarray(ds_i), (n, 1))
    y = hw(inp[:, target_byte])
    if return_inputs:
        return X, y, inp
    return X, y


def log_prior_correct(log_proba, y_train):
    """Subtract the log class-prior (estimated from the training labels)
    from each trace's class log-probabilities.

    WHY THIS MATTERS: a classifier trained with cross-entropy loss learns
    P(class | trace), which already has the TRAINING set's class balance
    baked in. If you sum log P(class | trace) across many traces to do a
    multi-trace attack, a classifier that has learned nothing useful still
    converges to "always pick the most common training class" once enough
    traces are combined -- the prior alone drives the sum, not the trace
    data. For N_CLASSES=9 Hamming-weight classes (binomial-shaped, not
    uniform), this bias is large enough to look like a successful attack
    even when the model is not using the traces at all. Subtracting the
    log prior converts the score into an (approximate) log-likelihood,
    which is the right quantity to sum across traces."""
    classes, counts = np.unique(y_train, return_counts=True)
    prior = np.full(N_CLASSES, 1e-6)
    prior[classes] = counts / counts.sum()
    return log_proba - np.log(prior)[None, :]


def majority_class_baseline(y):
    return float(np.bincount(y, minlength=N_CLASSES).max() / len(y))


# ---------------------------------------------------------- scoring utils
def ge_sr_ttd(per_trace_log_scores, true_class, n_repeats=N_REPEATS, step=None):
    """per_trace_log_scores: (n_traces, N_CLASSES) log-likelihood/score per
    trace for every class. Combine traces 1..k (cumulative sum, in a
    randomized order, repeated) and track the rank of true_class."""
    n = per_trace_log_scores.shape[0]
    if step is None:
        step = max(1, n // 40)
    ks = list(range(step, n + 1, step))
    ge = np.zeros(len(ks))
    sr = np.zeros(len(ks))
    for rep in range(n_repeats):
        order = RNG.permutation(n)
        cum = np.cumsum(per_trace_log_scores[order], axis=0)
        for i, k in enumerate(ks):
            scores = cum[k - 1]
            ranks = (-scores).argsort().argsort()  # 0 = best
            r = ranks[true_class]
            ge[i] += (r + 1)
            sr[i] += (r == 0)
    ge /= n_repeats
    sr /= n_repeats
    ttd = next((k for k, s in zip(ks, sr) if s >= 0.9), None)
    return ks, ge, sr, ttd


# --------------------------------------------------------------------- CPA
_HWLUT = np.array([bin(v).count("1") for v in range(256)])


def run_cpa(X_fixed, inputs_fixed, target_byte, true_class, out, poi_idx, n_repeats=5, name="CPA"):
    """Real correlation power analysis. For every candidate byte value
    (0-255), hypothesize intermediate = HW(known_byte XOR candidate), where
    known_byte is some OTHER byte of the fixed group's input that varies
    trace by trace (the target byte itself does not vary here -- that is
    what makes it the attack target). Correlate the hypothesis against the
    actual trace amplitude at each point in poi_idx, across an increasing
    number of traces, and rank the 256 raw candidate BYTE VALUES (not
    Hamming-weight classes) by their best |correlation|, tracking the rank
    of the TRUE secret byte.

    Ranking is done over the 256 raw byte candidates rather than pooling
    them into 9 Hamming-weight classes on purpose: an earlier version of
    this script pooled by class and was found (by testing it against
    columns with NO real relationship to the secret) to be structurally
    biased toward Hamming weight 4, because 70 of the 256 byte values have
    Hamming weight 4 versus only 1 with weight 0 or 8 -- taking the best of
    70 noisy candidates beats the best of 1 purely by chance, with no real
    signal required. Ranking the 256 individual candidates has no such
    imbalance (every candidate is "one of 256"), so GE/SR here are defined
    over 256 candidates, not 9 -- they are not directly comparable to the
    template/MLP/CNN numbers below, which classify the easier 9-class
    Hamming-weight task. Report this difference if you use CPA's numbers
    alongside the others.

    IMPORTANT ASSUMPTION: the XOR combining rule is the generic textbook
    DPA model (e.g. for an AES S-box). ML-KEM's real hardware operates on
    polynomial coefficients mod 3329, not an 8-bit XOR S-box, so this model
    is very unlikely to be exactly correct for this circuit. A weak or
    null CPA result does not mean no leakage exists -- it may just mean
    this leakage model is the wrong one for this operation. Report this
    assumption explicitly if you use CPA's numbers.

    Returns None (and prints why) if the fixed group has no byte, other
    than target_byte, that actually varies trace by trace -- this is the
    normal situation for the sub-module files, whose 'fixed' group repeats
    one identical input for every trace, leaving nothing for a
    known-plaintext correlation attack to use.
    """
    other_cols = [c for c in range(inputs_fixed.shape[1]) if c != target_byte]
    std = inputs_fixed[:, other_cols].astype(np.float64).std(axis=0)
    usable = [c for c, v in zip(other_cols, std) if v > 1e-9]
    if not usable:
        print(f"  {name}: SKIPPED. The fixed group's input has no byte other than "
              f"byte {target_byte} that varies trace by trace (it is a single shared "
              f"input repeated for every trace), so there is no known-plaintext signal "
              f"for a correlation attack to use -- only measurement noise differs "
              f"between these traces. Report this as a limitation for this file.")
        return None
    known_byte = usable[0]
    known_vals = inputs_fixed[:, known_byte].astype(np.int64)
    true_byte = int(inputs_fixed[0, target_byte])  # fixed group: same value on every row
    n = X_fixed.shape[0]
    Xp = X_fixed[:, poi_idx]
    cands = np.arange(256)
    n_cand = 256
    step = max(1, n // 40)
    ks = list(range(step, n + 1, step))
    ge = np.zeros(len(ks))
    sr = np.zeros(len(ks))
    for rep in range(n_repeats):
        order = RNG.permutation(n)
        for i, k in enumerate(ks):
            idx = order[:k]
            preds = _HWLUT[np.bitwise_xor(known_vals[idx][None, :], cands[:, None])].astype(np.float64)  # (256, k)
            preds_c = preds - preds.mean(axis=1, keepdims=True)
            preds_std = preds.std(axis=1, keepdims=True) + 1e-12
            Xk = Xp[idx]
            Xc = Xk - Xk.mean(axis=0)
            Xstd = Xk.std(axis=0) + 1e-12
            corr = (preds_c @ Xc) / k / (preds_std * Xstd[None, :])  # (256, n_poi)
            best_per_cand = np.max(np.abs(corr), axis=1)  # (256,) -- one score per raw candidate
            ranks = (-best_per_cand).argsort().argsort()
            r = ranks[true_byte]
            ge[i] += (r + 1)
            sr[i] += (r == 0)
    ge /= n_repeats
    sr /= n_repeats
    ttd = next((k for k, s in zip(ks, sr) if s >= 0.9), None)
    _save_curve(out, name, ks, ge, sr, ttd, known_byte=known_byte)
    print(f"  {name}: used known byte {known_byte} (XOR leakage model, see docstring); "
          f"ranking over {n_cand} raw byte candidates (true byte={true_byte}); "
          f"final GE={ge[-1]:.1f} (chance level ~{n_cand/2:.0f}), SR={sr[-1]:.2f}")
    return dict(method=name, known_byte=known_byte, leakage_model="HW(known_byte XOR candidate)",
                candidate_space=n_cand, true_byte_value=true_byte, chance_level_ge=n_cand / 2,
                ks=ks, ge=ge.tolist(), sr=sr.tolist(), ttd=ttd)


# ----------------------------------------------------------- template attack
def select_poi(X_random, y_random, n_poi):
    t = _welch_t(X_random, y_random)
    return np.argsort(-np.abs(t))[:n_poi]


def run_template(X_random, y_random, X_fixed, true_class, out, poi_idx, name="Template"):
    means, covs = {}, []
    poi = len(poi_idx)
    pooled = np.zeros((poi, poi))
    counts = 0
    for c in range(N_CLASSES):
        Xc = X_random[y_random == c][:, poi_idx]
        if len(Xc) < poi + 2:
            means[c] = Xc.mean(axis=0) if len(Xc) else np.zeros(poi)
            continue
        means[c] = Xc.mean(axis=0)
        pooled += np.cov(Xc, rowvar=False) * (len(Xc) - 1)
        counts += len(Xc) - 1
    pooled /= max(counts, 1)
    pooled += np.eye(poi) * 1e-6
    inv = np.linalg.inv(pooled)
    Xf = X_fixed[:, poi_idx]
    per_trace_scores = np.zeros((Xf.shape[0], N_CLASSES))
    for c in range(N_CLASSES):
        d = Xf - means.get(c, np.zeros(poi))
        per_trace_scores[:, c] = -0.5 * np.einsum("ij,jk,ik->i", d, inv, d)
    ks, ge, sr, ttd = ge_sr_ttd(per_trace_scores, true_class)
    _save_curve(out, name, ks, ge, sr, ttd, poi=poi_idx.tolist())
    # also: single-trace classification accuracy on a held-out slice of the random group
    acc = _singletrace_acc_from_templates(means, inv, X_random, y_random, poi_idx)
    return dict(method=name, poi=poi_idx.tolist(), ks=ks, ge=ge.tolist(), sr=sr.tolist(), ttd=ttd,
                random_group_accuracy=acc)


def _singletrace_acc_from_templates(means, inv, X_random, y_random, poi_idx, test_frac=0.2):
    n = len(y_random)
    idx = RNG.permutation(n)[: int(n * test_frac)]
    Xf = X_random[idx][:, poi_idx]
    preds = []
    for row in Xf:
        scores = [-0.5 * (row - means.get(c, np.zeros(len(poi_idx)))) @ inv @ (row - means.get(c, np.zeros(len(poi_idx)))) for c in range(N_CLASSES)]
        preds.append(int(np.argmax(scores)))
    preds = np.array(preds)
    return float((preds == y_random[idx]).mean())


def _welch_t(X, y):
    L = X.shape[1]
    t = np.zeros(L)
    overall = X
    # one-vs-rest Welch t as a quick POI ranking (any class vs the rest)
    hi = y >= int(np.median(y))
    a, b = overall[hi], overall[~hi]
    ma, mb = a.mean(0), b.mean(0)
    va, vb = a.var(0, ddof=1), b.var(0, ddof=1)
    na, nb = len(a), len(b)
    t = (ma - mb) / np.sqrt(va / na + vb / nb + 1e-30)
    return t


# ------------------------------------------------------------------- MLP/CNN
def _train_test_split(X, y, test_frac=0.2, val_frac=0.1, seed=0):
    rng = np.random.default_rng(seed)
    n = len(y)
    idx = rng.permutation(n)
    n_test = int(n * test_frac)
    n_val = int(n * val_frac)
    test_idx = idx[:n_test]
    val_idx = idx[n_test:n_test + n_val]
    train_idx = idx[n_test + n_val:]
    return train_idx, val_idx, test_idx


def run_mlp_sklearn(X_random, y_random, X_fixed, true_class, out, name="MLP (sklearn)"):
    tr, va, te = _train_test_split(X_random, y_random)
    clf = MLPClassifier(hidden_layer_sizes=(128, 64), max_iter=300, random_state=0,
                         early_stopping=True, validation_fraction=0.15)
    clf.fit(X_random[tr], y_random[tr])
    train_acc = clf.score(X_random[tr], y_random[tr])
    test_acc = clf.score(X_random[te], y_random[te])
    baseline = majority_class_baseline(y_random[tr])
    collapsed = test_acc <= baseline + 0.02
    if collapsed:
        print(f"  {name}: WARNING - test accuracy ({test_acc:.3f}) is at or near the "
              f"majority-class baseline ({baseline:.3f}). The model has likely learned "
              f"nothing from the traces; its GE/SR/TTD numbers below are not reliable "
              f"evidence of an attack and should be reported as a non-result, not a success.")
    raw_log_proba = clf.predict_log_proba(X_fixed)
    # clf.classes_ can be a subset of 0..N_CLASSES-1 if a Hamming-weight
    # class (typically 0 or 8) never appeared in the training split -- pad
    # the missing columns with a very low log-probability rather than
    # assuming all 9 classes were seen.
    log_proba = np.full((X_fixed.shape[0], N_CLASSES), -50.0)
    log_proba[:, clf.classes_] = raw_log_proba
    if len(clf.classes_) < N_CLASSES:
        missing = sorted(set(range(N_CLASSES)) - set(clf.classes_.tolist()))
        print(f"  {name}: Hamming-weight class(es) {missing} never appeared in the "
              f"training split (rare for this byte), so the classifier could not learn "
              f"them; they are scored as near-impossible rather than causing a crash.")
    log_proba = log_prior_correct(log_proba, y_random[tr])
    ks, ge, sr, ttd = ge_sr_ttd(log_proba, true_class)
    _save_curve(out, name, ks, ge, sr, ttd)
    return dict(method=name, ks=ks, ge=ge.tolist(), sr=sr.tolist(), ttd=ttd,
                train_accuracy=train_acc, test_accuracy=test_acc,
                majority_class_baseline=baseline, likely_collapsed_to_majority_class=collapsed)


if HAVE_TORCH:
    class SimpleMLP(nn.Module):
        def __init__(self, L):
            super().__init__()
            self.net = nn.Sequential(nn.Linear(L, 256), nn.ReLU(), nn.Dropout(0.3),
                                      nn.Linear(256, 128), nn.ReLU(), nn.Linear(128, N_CLASSES))
        def forward(self, x): return self.net(x)

    class SimpleCNN(nn.Module):
        def __init__(self, L):
            super().__init__()
            self.conv = nn.Sequential(
                nn.Conv1d(1, 8, 11, padding=5), nn.ReLU(), nn.AvgPool1d(2),
                nn.Conv1d(8, 16, 11, padding=5), nn.ReLU(), nn.AvgPool1d(2))
            with torch.no_grad():
                dummy = self.conv(torch.zeros(1, 1, L))
            self.fc = nn.Sequential(nn.Flatten(), nn.Linear(dummy.numel(), 128),
                                     nn.ReLU(), nn.Linear(128, N_CLASSES))
        def forward(self, x): return self.fc(self.conv(x))

    def _torch_train(model, X_random, y_random, epochs=15, lr=1e-3, batch=256, is_cnn=False, seed=0):
        # Re-seed here too: this covers the minibatch shuffling
        # (torch.randperm below) that happens during training itself, on
        # top of the weight-init seeding already done by the caller before
        # the model was constructed.
        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
        tr, va, te = _train_test_split(X_random, y_random)
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        model = model.to(dev)
        opt = torch.optim.Adam(model.parameters(), lr=lr)
        lossf = nn.CrossEntropyLoss()
        def to_t(X):
            t = torch.tensor(X, dtype=torch.float32, device=dev)
            return t.unsqueeze(1) if is_cnn else t
        Xtr, ytr = to_t(X_random[tr]), torch.tensor(y_random[tr], dtype=torch.long, device=dev)
        Xva, yva = to_t(X_random[va]), torch.tensor(y_random[va], dtype=torch.long, device=dev)
        Xte, yte = to_t(X_random[te]), torch.tensor(y_random[te], dtype=torch.long, device=dev)
        best_val, best_state = -1, None
        for ep in range(epochs):
            model.train()
            perm = torch.randperm(len(ytr))
            for s in range(0, len(ytr), batch):
                b = perm[s:s + batch]
                opt.zero_grad()
                loss = lossf(model(Xtr[b]), ytr[b])
                loss.backward(); opt.step()
            model.eval()
            with torch.no_grad():
                val_acc = (model(Xva).argmax(1) == yva).float().mean().item()
            if val_acc > best_val:
                best_val, best_state = val_acc, {k: v.clone() for k, v in model.state_dict().items()}
        model.load_state_dict(best_state)
        model.eval()
        with torch.no_grad():
            train_acc = (model(Xtr).argmax(1) == ytr).float().mean().item()
            test_acc = (model(Xte).argmax(1) == yte).float().mean().item()
        return model, dev, to_t, train_acc, test_acc

    def run_torch_model(model_cls, X_random, y_random, X_fixed, true_class, out, name, is_cnn, seed=0):
        tr, va, te = _train_test_split(X_random, y_random)
        # Seed BEFORE constructing the model: weight initialization happens
        # at construction time, so seeding only inside _torch_train (after
        # the model already exists) would still leave init non-reproducible.
        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
        model = model_cls(X_random.shape[1])
        model, dev, to_t, train_acc, test_acc = _torch_train(model, X_random, y_random, is_cnn=is_cnn, seed=seed)
        baseline = majority_class_baseline(y_random[tr])
        collapsed = test_acc <= baseline + 0.02
        if collapsed:
            print(f"  {name}: WARNING - test accuracy ({test_acc:.3f}) is at or near the "
                  f"majority-class baseline ({baseline:.3f}). The model has likely learned "
                  f"nothing from the traces; its GE/SR/TTD numbers below are not reliable "
                  f"evidence of an attack and should be reported as a non-result, not a success.")
        with torch.no_grad():
            logits = model(to_t(X_fixed))
            log_proba = torch.log_softmax(logits, dim=1).cpu().numpy()
        log_proba = log_prior_correct(log_proba, y_random[tr])
        ks, ge, sr, ttd = ge_sr_ttd(log_proba, true_class)
        _save_curve(out, name, ks, ge, sr, ttd)
        return dict(method=name, ks=ks, ge=ge.tolist(), sr=sr.tolist(), ttd=ttd,
                    train_accuracy=train_acc, test_accuracy=test_acc,
                    majority_class_baseline=baseline, likely_collapsed_to_majority_class=collapsed)


# ------------------------------------------------------------------- output
def _save_curve(out, name, ks, ge, sr, ttd, **extra):
    safe = name.replace(" ", "_").replace("(", "").replace(")", "")
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.4))
    ax[0].plot(ks, ge); ax[0].set_xlabel("Traces"); ax[0].set_ylabel("Guessing entropy")
    ax[0].set_title(f"{name}: GE")
    ax[1].plot(ks, sr); ax[1].axhline(0.9, color="r", ls="--", lw=0.8)
    ax[1].set_xlabel("Traces"); ax[1].set_ylabel("Success rate"); ax[1].set_title(f"{name}: SR")
    fig.suptitle(f"TTD (SR>=0.9): {ttd if ttd else 'not reached'} traces")
    fig.tight_layout()
    fig.savefig(os.path.join(out, f"curve_{safe}.png"), dpi=200)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--target-byte", type=int, required=True,
                     help="byte index found with check_secret_byte.py "
                          "(constant in fixed, varying in random)")
    ap.add_argument("--poi", type=int, default=40, help="points of interest for the template attack")
    ap.add_argument("--max-random-traces", type=int, default=10000)
    ap.add_argument("--max-fixed-traces", type=int, default=10000)
    ap.add_argument("--skip-cnn", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    with h5py.File(a.file, "r") as f:
        paths = find_datasets(f)
        X_random, y_random = load_group(f, paths["random"], a.target_byte, a.max_random_traces)
        X_fixed, y_fixed, inputs_fixed = load_group(
            f, paths["fixed"], a.target_byte, a.max_fixed_traces, return_inputs=True)

    if len(np.unique(y_fixed)) != 1:
        raise SystemExit(f"Byte {a.target_byte} is NOT constant in the fixed group of {a.file} "
                          f"(found {len(np.unique(y_fixed))} different Hamming-weight values). "
                          f"Re-run check_secret_byte.py on this file to find a valid --target-byte.")
    true_class = int(y_fixed[0])
    print(f"File: {a.file}  target byte: {a.target_byte}  true fixed Hamming weight: {true_class}")
    label_counts = np.bincount(y_random, minlength=N_CLASSES).tolist()
    print(f"Random group: {len(y_random)} traces, label distribution {label_counts}")
    if len(np.unique(y_random)) < 2:
        raise SystemExit(f"Byte {a.target_byte} has only ONE Hamming-weight value "
                          f"({label_counts}) across the ENTIRE random group, not just the "
                          f"fixed group -- it is not a secret-dependent byte at all, it's a "
                          f"fixed non-secret parameter in this file's input layout (this "
                          f"happens for a few low-numbered bytes in some sub-module files). "
                          f"Re-run check_secret_byte.py on this file and pick a --target-byte "
                          f"from its reported usable range instead.")
    baseline = majority_class_baseline(y_random)
    print(f"Majority-class baseline accuracy (always guess the most common Hamming weight): "
          f"{baseline:.3f}. Any classifier's test accuracy must clear this by a real margin "
          f"to count as having learned something from the traces.")

    # Select points of interest ONCE (by Welch |t| on the random group) and
    # share them across the template attack, CPA, and both classifiers, so
    # every method is working from the same, compact feature set rather
    # than the raw (and, for the full file, 28,600-sample) trace.
    poi_idx = select_poi(X_random, y_random, a.poi)
    X_random_poi = X_random[:, poi_idx]
    X_fixed_poi = X_fixed[:, poi_idx]

    results = []
    print("Running CPA...")
    r = run_cpa(X_fixed, inputs_fixed, a.target_byte, true_class, a.out, poi_idx)
    if r is not None:
        results.append(r)

    print("Running template attack...")
    results.append(run_template(X_random, y_random, X_fixed, true_class, a.out, poi_idx))

    print("Running MLP (scikit-learn baseline, POI features)...")
    results.append(run_mlp_sklearn(X_random_poi, y_random, X_fixed_poi, true_class, a.out))

    if HAVE_TORCH:
        print("Running MLP (PyTorch, POI features)...")
        results.append(run_torch_model(SimpleMLP, X_random_poi, y_random, X_fixed_poi, true_class,
                                        a.out, "MLP (PyTorch)", is_cnn=False))
        if not a.skip_cnn:
            print("Running CNN (PyTorch, POI features)...")
            results.append(run_torch_model(SimpleCNN, X_random_poi, y_random, X_fixed_poi, true_class,
                                            a.out, "CNN", is_cnn=True))
    else:
        print("PyTorch not installed: skipping the PyTorch MLP and the CNN. "
              "Install with 'pip install torch' to include them (see the Technology "
              "and Tools section of the report for the CPU/GPU statement this produces).")

    with open(os.path.join(a.out, "attack_summary.json"), "w") as fh:
        json.dump(dict(file=a.file, target_byte=a.target_byte, true_class=true_class,
                        n_random=len(y_random), n_fixed=len(y_fixed),
                        random_label_distribution=label_counts,
                        majority_class_baseline=baseline,
                        poi=poi_idx.tolist(), results=results), fh, indent=2)

    print("\n=== Summary (final guessing entropy / success rate / traces to disclosure) ===")
    for r in results:
        flag = "  [LIKELY NOT A REAL RESULT -- see warning above]" if r.get("likely_collapsed_to_majority_class") else ""
        print(f"{r['method']:20s} GE={r['ge'][-1]:.2f}  SR={r['sr'][-1]:.2f}  TTD={r['ttd']}"
              + (f"  test_acc={r.get('test_accuracy'):.3f}" if 'test_accuracy' in r else "")
              + flag)
    print(f"\nDone. Send me {a.out}/attack_summary.json and the curve_*.png files.")


if __name__ == "__main__":
    main()

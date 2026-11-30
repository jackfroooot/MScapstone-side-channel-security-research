#!/usr/bin/env python3
"""
profiled_eval.py -- statistically valid evaluation of the profiled attacks (RQ2, RQ3, RQ4).

WHY THIS SCRIPT EXISTS
sca_attacks.py attacks the 'fixed' group, which holds ONE secret value per
file. Re-ordering those traces 20 times does not create 20 independent
trials: it is one trial, and summing per-trace scores over thousands of
traces makes the pipeline pick some class with near-certainty even when the
training labels are shuffled (negative control, see the report). This script
evaluates the same models where independent trials actually exist:

  * The RANDOM group has a different secret on every trace. It is split once
    (fixed seed) into a profiling set (80%) and a held-out test set (20%), so
    every test trace is an independent trial with a known label.
  * Points of interest (POIs) are chosen on the profiling set ONLY, by the
    signal-to-noise ratio (SNR) of the label: top --poi1 points by
    first-order SNR plus top --poi2 points by second-order SNR (SNR of the
    centred-square samples), so masked designs get a fair chance.
  * Models: pooled-covariance Gaussian template with class priors (= LDA)
    and an MLP (scikit-learn). Same POIs, same split.

METRICS (all on the held-out test set)
  accuracy (Wilson 95% CI) vs the majority-class baseline (one-sided binomial test)
  balanced accuracy (chance = 1/9)
  perceived information (PI, bits per trace) with a bootstrap 95% CI:
        PI = H(Y) + mean(log2 p_model(true label | trace))
    PI > 0 means the model extracts real information about the secret from a
    single trace; PI <= 0 means it does no better than the label prior.
  permutation test: PI of the template model re-fitted on shuffled profiling
    labels (--perms times) -> p-value for "no exploitable leakage".
  McNemar test: template vs MLP, correct/incorrect on the same test traces (RQ3).
  fixed-group check: template posterior summed over the fixed group, with a
    permutation p-value for the rank of the true class (are the earlier
    "GE=1, SR=100%" results better than what shuffled labels produce?).

Label: Hamming weight (0-8) of --target-byte of the input row, as in sca_attacks.py.

Usage:
  python scripts\\profiled_eval.py --file dataset\\sec_sample_cbd_unprotected.h5 --target-byte 0 --out results\\eval_cbd_unprot
  python scripts\\profiled_eval.py --file dataset\\sec_sample_cbd_masked.h5 --target-byte 0 --n-random 200000 --out results\\eval_cbd_masked
"""
import argparse, json, os, time
import numpy as np
import h5py
from scipy import stats
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import balanced_accuracy_score

K = 9
HW = np.array([bin(v).count("1") for v in range(256)])
SEED = 0


def labels_for(ds_inputs, n, byte):
    if ds_inputs.ndim == 1 or ds_inputs.shape[0] == 1:
        row = np.asarray(ds_inputs).reshape(-1)
        return np.full(n, HW[row[byte]])
    return HW[np.asarray(ds_inputs[:n, byte])]


def block_rows(ds, target_values=6_000_000):
    rows = max(1, target_values // ds.shape[1])
    if ds.chunks:
        rows = max(ds.chunks[0], (rows // ds.chunks[0]) * ds.chunks[0])
    return rows


def snr_streaming(ds, y, train_mask):
    """Per-class sums of x^1..x^4 on profiling traces -> 1st and 2nd order SNR."""
    L = ds.shape[1]
    S = np.zeros((4, K, L))
    cnt = np.zeros(K)
    rows = block_rows(ds)
    n = len(y)
    for s in range(0, n, rows):
        e = min(s + rows, n)
        m = train_mask[s:e]
        if not m.any():
            continue
        x = np.asarray(ds[s:e])[m].astype(np.float64)
        yy = y[s:e][m]
        for c in np.unique(yy):
            xc = x[yy == c]
            p = xc
            for k in range(4):
                S[k, c] += p.sum(0)
                if k < 3:
                    p = p * xc
            cnt[c] += len(xc)
    ok = cnt > 1
    mean = S[0, ok] / cnt[ok, None]
    e2 = S[1, ok] / cnt[ok, None]
    var = e2 - mean ** 2
    w = cnt[ok] / cnt[ok].sum()
    snr1 = np.var(mean, axis=0) / (np.average(var, axis=0, weights=w) + 1e-12)
    # second order: per-class mean/var of (x - class-independent mean)^2
    gmean = (S[0, ok].sum(0)) / cnt[ok].sum()
    e3 = S[2, ok] / cnt[ok, None]
    e4 = S[3, ok] / cnt[ok, None]
    mu = gmean[None, :]
    m2 = e2 - 2 * mu * mean + mu ** 2                                   # E[(x-mu)^2 | c]
    m4 = e4 - 4 * mu * e3 + 6 * mu ** 2 * e2 - 4 * mu ** 3 * mean + mu ** 4
    v2 = np.maximum(m4 - m2 ** 2, 0)
    snr2 = np.var(m2, axis=0) / (np.average(v2, axis=0, weights=w) + 1e-12)
    return snr1, snr2, gmean


def load_poi(ds, n, poi, gmean, sq_idx):
    """Read n traces, keep POI columns; second-order POIs become centred squares."""
    out = np.empty((n, len(poi)), dtype=np.float32)
    rows = block_rows(ds)
    for s in range(0, n, rows):
        e = min(s + rows, n)
        x = np.asarray(ds[s:e])[:, poi].astype(np.float64)
        x[:, sq_idx] = (x[:, sq_idx] - gmean[poi][sq_idx]) ** 2
        out[s - 0:e] = x
    return out


def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z ** 2 / n
    c = (p + z ** 2 / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z ** 2 / (4 * n ** 2)) / d
    return c - h, c + h


def entropy_bits(y):
    p = np.bincount(y, minlength=K) / len(y)
    p = p[p > 0]
    return float(-(p * np.log2(p)).sum())


def full_log_proba(model, X):
    lp = np.full((len(X), K), -50.0)
    lp[:, model.classes_] = model.predict_log_proba(X)
    return lp


def perceived_info(lp, y, h):
    per = h + lp[np.arange(len(y)), y] / np.log(2)
    return float(per.mean()), per


def boot_ci(per, reps=1000, rng=None):
    rng = rng or np.random.default_rng(SEED)
    m = [per[rng.integers(0, len(per), len(per))].mean() for _ in range(reps)]
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def score_model(name, model, Xtr, ytr, Xte, yte, h):
    t0 = time.time()
    model.fit(Xtr, ytr)
    lp = full_log_proba(model, Xte)
    pred = lp.argmax(1)
    correct = pred == yte
    k = int(correct.sum())
    n = len(yte)
    maj_class = np.bincount(ytr, minlength=K).argmax()
    base = float((yte == maj_class).mean())
    pi, per = perceived_info(lp, yte, h)
    r = dict(model=name, n_test=n, accuracy=k / n, accuracy_ci95=wilson(k, n),
             majority_baseline=base,
             p_accuracy_above_baseline=float(stats.binomtest(k, n, base, alternative="greater").pvalue),
             balanced_accuracy=float(balanced_accuracy_score(yte, pred)),
             perceived_information_bits=pi, pi_ci95=boot_ci(per),
             fit_seconds=round(time.time() - t0, 1))
    return r, correct, model


def mcnemar(c1, c2):
    b = int((c1 & ~c2).sum())
    c = int((~c1 & c2).sum())
    if b + c == 0:
        return dict(only_first_correct=b, only_second_correct=c, p_value=1.0)
    p = stats.binomtest(b, b + c, 0.5).pvalue
    return dict(only_first_correct=b, only_second_correct=c, p_value=float(p))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--target-byte", type=int, required=True)
    ap.add_argument("--n-random", type=int, default=10000, help="random-group traces to use")
    ap.add_argument("--n-fixed", type=int, default=10000, help="fixed-group traces for the fixed-group check")
    ap.add_argument("--poi1", type=int, default=20)
    ap.add_argument("--poi2", type=int, default=20)
    ap.add_argument("--perms", type=int, default=100)
    ap.add_argument("--test-frac", type=float, default=0.2)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    rng = np.random.default_rng(SEED)
    name = os.path.basename(a.file)
    print(f"File: {name}  target byte {a.target_byte}", flush=True)

    with h5py.File(a.file, "r") as f:
        dsR, dsF = f["random/traces"], f["fixed/traces"]
        inR = f["random/inputs"] if "random/inputs" in f else f["random/input"]
        inF = f["fixed/inputs"] if "fixed/inputs" in f else f["fixed/input"]
        n = min(a.n_random, dsR.shape[0])
        y = labels_for(inR, n, a.target_byte)
        true_fixed = int(labels_for(inF, 1, a.target_byte)[0])
        test_mask = np.zeros(n, bool)
        test_mask[rng.permutation(n)[: int(n * a.test_frac)]] = True
        train_mask = ~test_mask
        print(f"  random group: {n:,} traces ({train_mask.sum():,} profiling / {test_mask.sum():,} test); "
              f"label counts {np.bincount(y, minlength=K).tolist()}", flush=True)

        snr1, snr2, gmean = snr_streaming(dsR, y, train_mask)
        p1 = np.argsort(-snr1)[: a.poi1]
        p2 = [i for i in np.argsort(-snr2) if i not in set(p1)][: a.poi2]
        poi = np.concatenate([p1, np.array(p2, dtype=int)])
        sq_idx = np.arange(len(p1), len(poi))
        print(f"  max SNR 1st order {snr1.max():.4f} (sample {snr1.argmax()}), "
              f"2nd order {snr2.max():.4f} (sample {snr2.argmax()})", flush=True)
        X = load_poi(dsR, n, poi, gmean, sq_idx)
        nF = min(a.n_fixed, dsF.shape[0])
        XF = load_poi(dsF, nF, poi, gmean, sq_idx)

    sc = StandardScaler().fit(X[train_mask])
    Xtr, Xte, XFs = sc.transform(X[train_mask]), sc.transform(X[test_mask]), sc.transform(XF)
    ytr, yte = y[train_mask], y[test_mask]
    h = entropy_bits(ytr)

    results = []
    r_t, c_t, lda = score_model("Template (pooled covariance, LDA)", LinearDiscriminantAnalysis(), Xtr, ytr, Xte, yte, h)
    results.append(r_t)
    print(f"  template: acc {r_t['accuracy']:.3f} (baseline {r_t['majority_baseline']:.3f}), "
          f"bal.acc {r_t['balanced_accuracy']:.3f}, PI {r_t['perceived_information_bits']:+.4f} bits "
          f"[{r_t['pi_ci95'][0]:+.4f}, {r_t['pi_ci95'][1]:+.4f}]", flush=True)
    mlp = MLPClassifier(hidden_layer_sizes=(128, 64), max_iter=200, early_stopping=True,
                        validation_fraction=0.1, random_state=SEED)
    r_m, c_m, _ = score_model("MLP (128-64)", mlp, Xtr, ytr, Xte, yte, h)
    results.append(r_m)
    print(f"  MLP:      acc {r_m['accuracy']:.3f}, bal.acc {r_m['balanced_accuracy']:.3f}, "
          f"PI {r_m['perceived_information_bits']:+.4f} bits "
          f"[{r_m['pi_ci95'][0]:+.4f}, {r_m['pi_ci95'][1]:+.4f}]", flush=True)

    # permutation test on template PI
    null_pi = []
    for i in range(a.perms):
        ys = np.random.default_rng(1000 + i).permutation(ytr)
        m = LinearDiscriminantAnalysis().fit(Xtr, ys)
        null_pi.append(perceived_info(full_log_proba(m, Xte), yte, h)[0])
    null_pi = np.array(null_pi)
    p_perm = float((1 + (null_pi >= r_t["perceived_information_bits"]).sum()) / (1 + a.perms))

    # fixed-group check: posterior rank of the true class, real vs shuffled labels
    def fixed_rank(model):
        # Bayes over N traces with ONE secret: log P(c | all) = sum_i log p(x_i | c) + log P(c).
        # predict_log_proba already contains log P(c) on every trace, so remove it
        # per trace and add it back once (otherwise the prior is counted N times).
        log_prior = np.full(K, -50.0)
        log_prior[model.classes_] = np.log(model.priors_)
        lp = full_log_proba(model, XFs) - log_prior[None, :]
        s = lp.sum(0) + log_prior
        return int((s > s[true_fixed]).sum()) + 1
    real_rank = fixed_rank(lda)
    null_ranks = []
    for i in range(a.perms):
        ys = np.random.default_rng(5000 + i).permutation(ytr)
        null_ranks.append(fixed_rank(LinearDiscriminantAnalysis().fit(Xtr, ys)))
    null_ranks = np.array(null_ranks)
    p_fixed = float((1 + (null_ranks <= real_rank).sum()) / (1 + a.perms))

    out = dict(file=name, target_byte=a.target_byte, n_random=n, n_test=int(test_mask.sum()),
               n_fixed=nF, label_entropy_bits=h, poi=poi.tolist(), n_poi_second_order=len(sq_idx),
               max_snr_first_order=float(snr1.max()), max_snr_second_order=float(snr2.max()),
               models=results,
               template_permutation_test=dict(perms=a.perms, null_pi_mean=float(null_pi.mean()),
                                              null_pi_max=float(null_pi.max()), p_value=p_perm),
               mcnemar_template_vs_mlp=mcnemar(c_t, c_m),
               fixed_group_check=dict(true_class=true_fixed, template_rank_of_true_class=real_rank,
                                      shuffled_label_rank_distribution=np.bincount(null_ranks, minlength=K + 1)[1:].tolist(),
                                      p_value=p_fixed,
                                      note="one secret -> one trial; p = share of shuffled-label fits "
                                           "ranking the true class at least as well"))
    with open(os.path.join(a.out, "profiled_eval_summary.json"), "w") as fh:
        json.dump(out, fh, indent=2)
    mc = out["mcnemar_template_vs_mlp"]
    print(f"  permutation test (template PI): p = {p_perm:.3f}   "
          f"McNemar template vs MLP: {mc['only_first_correct']} vs {mc['only_second_correct']}, p = {mc['p_value']:.3g}")
    print(f"  fixed group: true class {true_fixed} ranked {real_rank}/9; shuffled-label ranks "
          f"{out['fixed_group_check']['shuffled_label_rank_distribution']} -> p = {p_fixed:.3f}")
    print(f"  saved: {a.out}", flush=True)


if __name__ == "__main__":
    main()

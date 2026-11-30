#!/usr/bin/env python3
"""Figures for the sample-size experiment and the MLP sweep.  Usage: python make_experiment_figures.py <results dir> <fig dir>"""
import json, os, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
TEAL, NAVY, ORANGE, GREY, BLUE = "#1A9988", "#1C3678", "#EB5600", "#595959", "#6AA4C8"
COL = {"Decoder": NAVY, "CBD sampler": TEAL, "Comparison": ORANGE}
res, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
try:
    from matplotlib import font_manager as fm
    import glob
    for f in glob.glob(os.path.expanduser("~/.fonts/*.ttf")):
        fm.fontManager.addfont(f)
    plt.rcParams["font.family"] = "Lato"
except Exception:
    pass


def style(ax):
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.spines["left"].set_color(GREY); ax.spines["bottom"].set_color(GREY)
    ax.tick_params(colors=GREY, labelsize=8)


p = os.path.join(res, "sample_size", "sample_size_summary.json")
if os.path.exists(p):
    d = json.load(open(p))
    fig, axes = plt.subplots(1, 2, figsize=(8.6, 3.0), dpi=250)
    ax = axes[0]
    for name, v in d.items():
        N = [r["N"] for r in v["rows"]]; det = [r["detection_rate"] for r in v["rows"]]
        ax.plot(N, det, "-o", color=COL[name], ms=3.5, lw=1.8, label=f"{name} (pred. {int(v['n_pred_both_halves']):,})")
        ax.axvline(v["n_pred_both_halves"], color=COL[name], ls=":", lw=1.3)
        fa = [r["false_alarm_rate"] for r in v["rows"] if r["false_alarm_rate"] is not None]
    ax.axhline(0.95, color=GREY, ls="--", lw=0.8)
    ax.text(28, 0.88, "95% power", color=GREY, fontsize=7.5)
    ax.plot([], [], color=GREY, ls=":", label="dotted = power-analysis prediction")
    ax.set_xscale("log"); ax.set_ylim(-0.03, 1.05)
    ax.set_xlabel("traces per group (N)", fontsize=8.5, color=GREY)
    ax.set_ylabel("share of runs detecting the leak", fontsize=8.5, color=GREY)
    ax.set_title("Empirical power vs. N (50 random subsets each)", fontsize=9.5, loc="left")
    ax.legend(fontsize=7, frameon=True, framealpha=0.95, edgecolor="white", loc="lower right", bbox_to_anchor=(1.0, 0.04))
    style(ax)
    ax = axes[1]
    for name, v in d.items():
        N = np.array([r["N"] for r in v["rows"]])
        ax.plot(N, [r["mean_max_t"] for r in v["rows"]], "o", color=COL[name], ms=3.5, label=name)
        ax.plot(N, [r["theory_max_t"] for r in v["rows"]], "-", color=COL[name], lw=1.2, alpha=0.7)
    ax.axhline(4.5, color=ORANGE, ls="--", lw=1)
    ax.text(28, 5.2, "|t| = 4.5", color=ORANGE, fontsize=7.5)
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("traces per group (N)", fontsize=8.5, color=GREY)
    ax.set_ylabel("max |t|", fontsize=8.5, color=GREY)
    ax.set_title("max |t| grows as d·√(N/2)  (dots = data, lines = theory)", fontsize=9.5, loc="left")
    ax.legend(fontsize=7, frameon=False, loc="upper left")
    style(ax)
    plt.tight_layout()
    plt.savefig(os.path.join(out, "fig_sample_size_experiment.png"), facecolor="white", bbox_inches="tight")
    plt.close()

# ---- MLP sweep: merge main run + optional full-design run (results/mlp_sweep_full)
d = {}
for sub in ("mlp_sweep", "mlp_sweep_full"):
    p = os.path.join(res, sub, "mlp_sweep_summary.json")
    if os.path.exists(p):
        d.update(json.load(open(p)))
if d:
    COL.setdefault("Full design", BLUE)
    MK = {"Decoder": "o", "CBD sampler": "s", "Comparison": "^", "Full design": "D"}
    names = list(d.keys())
    configs = list(dict.fromkeys(r["config"] for r in d[names[0]]["mlp_runs"]))
    short = {"A (64)": "A  (64)", "B (128,64) baseline": "B  (128,64)*", "C (256,128)": "C  (256,128)",
             "D (512,256,128)": "D  (512,256,128)", "E (128,64) L2=1e-2": "E  B + L2 1e-2",
             "F (128,64) tanh": "F  B + tanh", "G (256,128) lr=1e-4": "G  C + lr 1e-4"}
    labels = ["Template (LDA)"] + [short.get(c, c) for c in configs]
    fig, axes = plt.subplots(1, 2, figsize=(7.4, 3.3), dpi=250, gridspec_kw=dict(width_ratios=[1.45, 1]))
    # left: dot plot, one row per model
    ax = axes[0]
    yy = np.arange(len(labels))[::-1]
    ax.axvspan(0, 0.06, color=TEAL, alpha=0.10, lw=0)
    ax.text(0.003, yy[0] + 0.55, "PI > 0:\nmodel learned", fontsize=7, color=TEAL, va="top")
    allv = []
    for name in names:
        v = d[name]
        vals = [v["template"]["pi"]] + [np.mean([r["pi"] for r in v["mlp_runs"] if r["config"] == c]) for c in configs]
        allv.append(vals)
        ax.scatter(vals, yy, s=22, marker=MK.get(name, "o"), color=COL[name], label=name, zorder=3,
                   edgecolor="white", linewidth=0.5)
    mean = np.mean(allv, axis=0)
    ax.scatter(mean, yy, s=110, marker="|", color="#1A1A1A", linewidth=2, zorder=4, label="mean of blocks")
    ax.axvline(0, color="#1A1A1A", lw=0.9)
    ax.set_yticks(yy); ax.set_yticklabels(labels, fontsize=8)
    ax.set_xlim(-0.20, 0.06)
    ax.set_ylim(-0.7, len(labels) - 0.2)
    ax.set_xlabel("perceived information, bits (MLP: mean of 3 seeds)", fontsize=8, color=GREY)
    ax.set_title("Every model sits left of 0", fontsize=9.5, loc="left", fontweight="bold")
    ax.legend(fontsize=6.8, frameon=False, loc="lower left", handletextpad=0.3, borderaxespad=0.2)
    style(ax); ax.spines["left"].set_visible(False); ax.tick_params(axis="y", length=0)
    ax.grid(axis="x", color="#E5E5E5", lw=0.6); ax.set_axisbelow(True)
    # right: learning curve, mean over blocks
    ax = axes[1]
    LS = (("Template", "Template", "-", NAVY), ("MLP B (128,64)", "MLP B (14k weights)", "--", TEAL),
          ("MLP D (512,256,128)", "MLP D (186k weights)", ":", ORANGE))
    ns = [1000, 2000, 4000, 8000]
    for key, lab, ls, col in LS:
        m = [np.mean([r["pi"] for nm in names for r in d[nm]["learning_curve"]
                      if r["model"] == key and r["n_profiling"] == n]) for n in ns]
        ax.plot(ns, m, ls, marker="o", ms=3.5, color=col, lw=1.6, label=lab)
    ax.axhline(0, color="#1A1A1A", lw=0.9)
    ax.set_xscale("log"); ax.set_xticks(ns); ax.set_xticklabels(["1k", "2k", "4k", "8k"]); ax.minorticks_off()
    ax.set_ylim(-0.75, 0.05)
    ax.set_xlabel("profiling traces", fontsize=8, color=GREY)
    ax.set_ylabel("PI, bits (mean of blocks)", fontsize=8, color=GREY)
    ax.set_title("More data: closer to 0, never above", fontsize=9.5, loc="left", fontweight="bold")
    ax.legend(fontsize=7, frameon=False, loc="lower right")
    style(ax); ax.grid(axis="y", color="#E5E5E5", lw=0.6); ax.set_axisbelow(True)
    plt.tight_layout(w_pad=1.5)
    plt.savefig(os.path.join(out, "fig_mlp_sweep.png"), facecolor="white", bbox_inches="tight")
    plt.close()
    # slide versions: dot plot alone, learning curve alone (sized for the slide, true font sizes)
    fig, ax = plt.subplots(figsize=(4.3, 3.15), dpi=250)
    ax.axvspan(0, 0.06, color=TEAL, alpha=0.10, lw=0)
    ax.text(0.03, (yy[0] + yy[-1]) / 2, "PI > 0 = model learned\nsomething (none here)", fontsize=8.5,
            color=TEAL, va="center", ha="center", rotation=90)
    for name, vals in zip(names, allv):
        ax.scatter(vals, yy, s=42, marker=MK.get(name, "o"), color=COL[name], label=name, zorder=3,
                   edgecolor="white", linewidth=0.5)
    ax.scatter(mean, yy, s=190, marker="|", color="#1A1A1A", linewidth=2.2, zorder=4, label="mean")
    ax.axvline(0, color="#1A1A1A", lw=0.9)
    ax.set_yticks(yy); ax.set_yticklabels([l.split("  ")[0] if "  " in l else "Template" for l in labels], fontsize=10.5)
    ax.set_xlim(-0.17, 0.06); ax.set_ylim(-0.6, len(labels) - 0.4)
    ax.set_xlabel("perceived information (bits)", fontsize=10, color=GREY)
    ax.legend(fontsize=9, frameon=False, loc="lower center", bbox_to_anchor=(0.42, 1.0), ncol=3,
              handletextpad=0.2, columnspacing=0.9)
    style(ax); ax.spines["left"].set_visible(False); ax.tick_params(axis="y", length=0)
    ax.tick_params(axis="x", labelsize=9.5); ax.tick_params(axis="y", labelsize=10.5)
    ax.set_xticks([-0.15, -0.1, -0.05, 0, 0.05])
    ax.grid(axis="x", color="#E5E5E5", lw=0.6); ax.set_axisbelow(True)
    plt.tight_layout()
    plt.savefig(os.path.join(out, "fig_mlp_sweep_dots.png"), facecolor="white", bbox_inches="tight")
    plt.close()
    fig, ax = plt.subplots(figsize=(5.2, 3.0), dpi=250)
    for key, lab, ls, col in LS:
        m = [np.mean([r["pi"] for nm in names for r in d[nm]["learning_curve"]
                      if r["model"] == key and r["n_profiling"] == n]) for n in ns]
        ax.plot(ns, m, ls, marker="o", ms=4, color=col, lw=1.8, label=lab)
    ax.axhline(0, color="#1A1A1A", lw=0.9)
    ax.set_xscale("log"); ax.set_xticks(ns); ax.set_xticklabels(["1,000", "2,000", "4,000", "8,000"]); ax.minorticks_off()
    ax.set_ylim(-0.75, 0.05)
    ax.set_xlabel("profiling traces", fontsize=9, color=GREY)
    ax.set_ylabel("perceived information (bits)\nmean of blocks", fontsize=9, color=GREY)
    ax.legend(fontsize=8, frameon=False, loc="lower right")
    style(ax); ax.tick_params(labelsize=9); ax.grid(axis="y", color="#E5E5E5", lw=0.6); ax.set_axisbelow(True)
    plt.tight_layout()
    plt.savefig(os.path.join(out, "fig_mlp_learning_curve.png"), facecolor="white", bbox_inches="tight")
    plt.close()
print("figures saved to", out)

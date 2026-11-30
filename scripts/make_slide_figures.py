#!/usr/bin/env python3
"""Builds the figures for the revised slide deck from the saved result files.
Run from run_setup:  python scripts\\make_slide_figures.py
Writes PNGs to results\\figures\\
"""
import json, os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

R = "results"
OUT = os.path.join("results", "figures")
os.makedirs(OUT, exist_ok=True)
NAVY, RUST, TEAL, BLUE, GREY = "#002F4A", "#B85741", "#009384", "#7FA7D3", "#8A8F96"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.titleweight": "bold", "axes.titlesize": 12})
BLOCKS = [("full", "Full design"), ("decoder", "Decoder"), ("cbd", "CBD sampler"), ("cmp", "Comparison")]


def tv(name):
    with open(os.path.join(R, f"tvla_{name}", "tvla_orders_summary.json")) as f:
        return json.load(f)


def save(fig, name):
    fig.savefig(os.path.join(OUT, name), dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("wrote", name)


# ---- RQ1: unprotected leakage per block
fig, ax = plt.subplots(figsize=(5.6, 3.6))
x = np.arange(len(BLOCKS))
t1 = [tv(f"{b}_unprot")["first_order"]["all"]["max_abs_t"] for b, _ in BLOCKS]
t2 = [tv(f"{b}_unprot")["second_order"]["all"]["max_abs_t"] for b, _ in BLOCKS]
cyc = [tv(f"{b}_unprot")["first_order"]["all"] for b, _ in BLOCKS]
ax.bar(x - 0.2, t1, 0.4, color=NAVY, label="1st order")
ax.bar(x + 0.2, t2, 0.4, color=BLUE, label="2nd order")
ax.axhline(4.5, color=RUST, ls="--", lw=1.2)
ax.text(3.62, 5.3, "|t| = 4.5", color=RUST, fontsize=9, ha="right")
ax.set_yscale("log")
ax.set_ylim(1, 400)
for i, c in enumerate(cyc):
    ax.text(i - 0.2, t1[i] * 1.15, f"{t1[i]:.0f}", ha="center", fontsize=9, color=NAVY)
    ax.text(i, 1.25, f"{c['flagged_cycles']}/{c['total_cycles']}\ncycles", ha="center", fontsize=8.5, color="white",
            fontweight="bold")
ax.set_xticks(x, [n for _, n in BLOCKS])
ax.set_ylabel("Max |t| (log scale)")
ax.set_title("Unprotected design: every block leaks (10,000 traces/group)")
ax.legend(frameon=False, loc="upper left")
save(fig, "fig_rq1_unprotected_leakage.png")

# ---- RQ4: unprotected vs masked, both orders
fig, axs = plt.subplots(1, 2, figsize=(9.2, 3.5), sharey=True)
for ax, order, lab in ((axs[0], "first_order", "First order"), (axs[1], "second_order", "Second order")):
    u = [tv(f"{b}_unprot")[order]["all"]["max_abs_t"] for b, _ in BLOCKS]
    m = [tv(f"{b}_masked")[order]["all"]["max_abs_t"] for b, _ in BLOCKS]
    ax.bar(x - 0.2, u, 0.4, color=RUST, label="Unprotected (10k traces/group)")
    ax.bar(x + 0.2, m, 0.4, color=TEAL, label="Masked (100k-1M traces/group)")
    ax.axhline(4.5, color=NAVY, ls="--", lw=1.2)
    for i in range(len(BLOCKS)):
        ax.text(i + 0.2, m[i] * 0.62, f"{m[i]:.1f}", ha="center", fontsize=8.5, color="white",
                fontweight="bold")
    ax.set_yscale("log"); ax.set_ylim(1, 400)
    ax.set_xticks(x, ["Full", "Decoder", "CBD", "Compare"])
    ax.set_title(lab)
axs[0].set_ylabel("Max |t| (log scale)")
axs[0].text(-0.55, 7.0, "|t| = 4.5", color=NAVY, fontsize=9)
axs[1].legend(frameon=False, loc="upper left", fontsize=9)
fig.suptitle("Masking removes all detectable leakage, with 10x-100x more traces", fontweight="bold", y=1.02)
save(fig, "fig_rq4_unprot_vs_masked.png")

# ---- RQ4: leakage map, comparison block
fig, axs = plt.subplots(2, 1, figsize=(9.2, 3.7), sharex=True)
for ax, name, col, lab in ((axs[0], "cmp_unprot", RUST, "Unprotected, 10,000 traces/group"),
                           (axs[1], "cmp_masked", TEAL, "Masked, 1,000,000 traces/group")):
    d = np.load(os.path.join(R, f"tvla_{name}", "tvla_orders_t.npz"))
    ax.plot(d["t1"], color=col, lw=0.7)
    ax.axhline(4.5, color=NAVY, ls="--", lw=0.9); ax.axhline(-4.5, color=NAVY, ls="--", lw=0.9)
    ax.set_ylabel("1st-order t")
    ax.set_title(lab, fontsize=10, loc="left")
axs[1].set_ylim(-10, 10)
axs[1].set_xlabel("Sample index (10 samples = 1 clock cycle)")
fig.suptitle("Comparison block: TVLA leakage map before and after masking", fontweight="bold", y=1.0)
fig.tight_layout()
save(fig, "fig_rq4_leakage_map_comparison.png")

# ---- RQ2: perceived information with CI
EV = [("full_unprot_b767", "Full (b767)"), ("decoder_unprot", "Decoder (b0)"),
      ("cbd_unprot", "CBD (b0)"), ("cmp_unprot", "Comparison (b12)")]
fig, ax = plt.subplots(figsize=(5.6, 3.5))
for j, (name, lab) in enumerate(EV):
    with open(os.path.join(R, f"eval_{name}", "profiled_eval_summary.json")) as f:
        e = json.load(f)
    for k, (m, col, dx) in enumerate(((e["models"][0], NAVY, -0.12), (e["models"][1], RUST, 0.12))):
        pi, (lo, hi) = m["perceived_information_bits"], m["pi_ci95"]
        ax.errorbar(j + dx, pi, yerr=[[pi - lo], [hi - pi]], fmt="o", color=col, capsize=4,
                    label=("Template (LDA)" if k == 0 else "MLP") if j == 0 else None)
ax.axhline(0, color=GREY, lw=1)
ax.text(3.45, 0.006, "0 = learns nothing", fontsize=8.5, color=GREY, ha="right")
ax.set_xticks(range(len(EV)), [l for _, l in EV], fontsize=9.5)
ax.set_ylabel("Perceived information\n(bits per trace, 95% CI)")
ax.set_title("Held-out test traces: no model beats the prior")
ax.legend(frameon=False, loc="lower left", fontsize=9)
save(fig, "fig_rq2_perceived_information.png")

# ---- Beginner figures from REAL data: decoder, unprotected
import h5py
DEC = os.path.join("dataset", "sec_decoder_unprotected.h5")
tdec = np.load(os.path.join(R, "tvla_decoder_unprot", "tvla_orders_t.npz"))["t1"]
leak_pt = int(np.argmax(np.abs(tdec)))
quiet_pt = int(np.argmin(np.abs(tdec[50:-50]))) + 50
with h5py.File(DEC, "r") as f:
    Ff = np.asarray(f["fixed/traces"][:]).astype(np.float64)
    Rr = np.asarray(f["random/traces"][:]).astype(np.float64)
    inputs_rows = np.asarray(f["random/inputs"][:3]).tolist()
    fixed_input = np.asarray(f["fixed/input"][()]).tolist()
    ystep = float(f["settings"].attrs["y step"])

# what a trace looks like
fig, axs = plt.subplots(2, 1, figsize=(9.2, 3.9), sharex=True)
axs[0].plot(Rr[0], color=NAVY, lw=0.6)
axs[0].set_title("One raw power trace (2,640 samples = 264 clock cycles)", fontsize=10, loc="left")
axs[0].set_ylabel("Scope counts")
axs[0].axvspan(leak_pt - 60, leak_pt + 60, color=BLUE, alpha=0.25)
axs[0].text(leak_pt + 70, 52, "zoomed below", fontsize=8.5, color=NAVY)
fig.delaxes(axs[1])
ax2 = fig.add_subplot(2, 1, 2)
win = np.arange(leak_pt - 60, leak_pt + 61)
ax2.plot(win, Ff.mean(0)[win], color=RUST, lw=1.4, marker="o", ms=2.5, label="Average of 10,000 fixed-input traces")
ax2.plot(win, Rr.mean(0)[win], color=TEAL, lw=1.4, marker="o", ms=2.5, label="Average of 10,000 random-input traces")
ax2.annotate(f"gap = leak (t = {tdec[leak_pt]:.0f})", xy=(leak_pt, Ff.mean(0)[leak_pt]),
             xytext=(leak_pt + 18, Ff.mean(0)[leak_pt] - 4), fontsize=9, color=NAVY,
             arrowprops=dict(arrowstyle="->", color=NAVY))
ax2.set_title(f"Zoom: the two group averages around sample {leak_pt}", fontsize=10, loc="left")
ax2.set_ylabel("Scope counts")
ax2.set_xlabel("Time (sample index; 1 sample = 5 ns, 10 samples = 1 clock cycle)")
ax2.legend(frameon=False, fontsize=8.5, loc="upper left", ncol=2, bbox_to_anchor=(0, 1.0))
ax2.set_ylim(ax2.get_ylim()[0], ax2.get_ylim()[1] + 25)
axs[0].set_xlabel("")
fig.tight_layout()
save(fig, "fig_data_trace.png")

# what TVLA sees at one point
fig, axs = plt.subplots(1, 2, figsize=(9.2, 3.2), sharey=True)
for ax, pt, lab in ((axs[0], quiet_pt, "A quiet point"), (axs[1], leak_pt, "A leaking point")):
    a, b = Ff[:, pt], Rr[:, pt]
    lo, hi = min(a.min(), b.min()), max(a.max(), b.max())
    bins = np.arange(lo - 0.5, hi + 1.5, 1)
    ax.hist(b, bins=bins, color=TEAL, alpha=0.6, label="random inputs", density=True)
    ax.hist(a, bins=bins, color=RUST, alpha=0.6, label="fixed input", density=True)
    ax.axvline(a.mean(), color=RUST, lw=1.5); ax.axvline(b.mean(), color=TEAL, lw=1.5)
    ax.set_title(f"{lab} (sample {pt}): t = {tdec[pt]:+.1f}", fontsize=10.5)
    ax.set_xlabel("Power reading (scope counts)")
axs[0].set_ylabel("Share of traces")
axs[0].legend(frameon=False, fontsize=9)
fig.suptitle("TVLA compares the two groups at every point in time (real decoder data)", fontweight="bold", y=1.03)
fig.tight_layout()
save(fig, "fig_tvla_explained.png")

# second-order idea (simulated)
rng = np.random.default_rng(3)
fx = rng.normal(0, 1.0, 20000)            # fixed group: shares cancel the same way -> smaller spread
rx = rng.normal(0, 1.35, 20000)           # random group: same average, larger spread
fig, axs = plt.subplots(1, 2, figsize=(9.2, 3.0))
bins = np.linspace(-5, 5, 60)
axs[0].hist(rx, bins=bins, color=TEAL, alpha=0.6, density=True, label="random")
axs[0].hist(fx, bins=bins, color=RUST, alpha=0.6, density=True, label="fixed")
axs[0].set_title("Masked: averages are equal, so 1st-order t ~ 0", fontsize=10.5)
axs[0].legend(frameon=False, fontsize=9)
axs[0].set_xlabel("Power reading (centred)")
bins2 = np.linspace(0, 12, 60)
axs[1].hist(rx ** 2, bins=bins2, color=TEAL, alpha=0.6, density=True)
axs[1].hist(fx ** 2, bins=bins2, color=RUST, alpha=0.6, density=True)
axs[1].axvline((fx ** 2).mean(), color=RUST, lw=1.5); axs[1].axvline((rx ** 2).mean(), color=TEAL, lw=1.5)
axs[1].set_title("After squaring: the averages now differ", fontsize=10.5)
axs[1].set_xlabel("(Power reading - average)²")
fig.suptitle("Second-order TVLA: square each centred reading, then run the same t-test  (simulated illustration)",
             fontweight="bold", y=1.03, fontsize=11)
fig.tight_layout()
save(fig, "fig_second_order_explained.png")

# template attack idea (simulated)
rng = np.random.default_rng(5)
fig, ax = plt.subplots(figsize=(4.6, 3.6))
cols = [NAVY, TEAL, RUST]
for k, (mx, my) in enumerate([(-1.5, -1.0), (0.2, 0.6), (1.7, -0.6)]):
    pts = rng.multivariate_normal([mx, my], [[0.35, 0.12], [0.12, 0.25]], 120)
    ax.scatter(pts[:, 0], pts[:, 1], s=6, color=cols[k], alpha=0.45)
    t_ = np.linspace(0, 2 * np.pi, 100)
    ax.plot(mx + 1.2 * np.cos(t_) * 0.6, my + 1.2 * np.sin(t_) * 0.5, color=cols[k], lw=1.5)
    ax.text(mx, my + 0.95, f"template\nlabel {k + 3}", ha="center", fontsize=8.5, color=cols[k], fontweight="bold")
ax.scatter([0.35], [0.45], marker="*", s=260, color="#F2B705", edgecolor="black", zorder=5)
ax.annotate("new trace:\nclosest to label 4", xy=(0.35, 0.45), xytext=(0.9, 1.75), fontsize=9,
            arrowprops=dict(arrowstyle="->"))
ax.set_xlabel("Power at time point A"); ax.set_ylabel("Power at time point B")
ax.set_xticks([]); ax.set_yticks([])
ax.set_ylim(-2.3, 2.6)
ax.set_title("Template attack (simulated illustration)", fontsize=10.5)
save(fig, "fig_template_explained.png")

with open(os.path.join(OUT, "data_snippets.json"), "w") as fh:
    json.dump(dict(decoder_random_inputs_first3=inputs_rows, decoder_fixed_input=fixed_input,
                   leak_point=leak_pt, quiet_point=quiet_pt, t_leak=float(tdec[leak_pt]),
                   t_quiet=float(tdec[quiet_pt]), y_step_volts=ystep), fh, indent=1)
print("wrote data_snippets.json")

# ---- Negative control: CBD fixed-group rank under shuffled labels
with open(os.path.join(R, "eval_cbd_unprot", "profiled_eval_summary.json")) as f:
    e = json.load(f)["fixed_group_check"]
dist = e["shuffled_label_rank_distribution"]
fig, ax = plt.subplots(figsize=(5.0, 3.3))
ranks = np.arange(1, len(dist) + 1)
ax.bar(ranks, dist, color=BLUE)
ax.bar([1], [dist[0]], color=RUST)
ax.annotate(f"Real labels: rank {e['template_rank_of_true_class']}\n"
            f"Shuffled labels reach rank 1 in {dist[0]}% of fits\n(p = {e['p_value']:.2f})",
            xy=(1, dist[0]), xytext=(3.2, max(dist) * 0.75), fontsize=9.5,
            arrowprops=dict(arrowstyle="->", color=NAVY), color=NAVY)
ax.set_xticks(ranks)
ax.set_xlabel("Rank of the true Hamming-weight class (1 = 'recovered')")
ax.set_ylabel("Shuffled-label fits (of 100)")
ax.set_title("CBD sampler: the '100% success' is not significant")
save(fig, "fig_negative_control_cbd.png")

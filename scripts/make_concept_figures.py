#!/usr/bin/env python3
"""Illustrative (simulated) figures for the beginner slides: masking data flow and TVLA vs CPA.
No measured data is used; every figure is labelled 'simulated'.
Run from run_setup:  python scripts\\make_concept_figures.py   ->  results\\figures\\
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = os.path.join("results", "figures")
os.makedirs(OUT, exist_ok=True)
NAVY, RUST, TEAL, GREY, INK = "#002F4A", "#B85741", "#009384", "#9AA1A8", "#1F2328"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.titleweight": "bold", "axes.titlesize": 10.5})
rng = np.random.default_rng(7)
Q = 3329
T = np.arange(80)
hw = np.vectorize(lambda v: bin(int(v)).count("1"))


def bump(center, height, width=3.0):
    return height * np.exp(-0.5 * ((T - center) / width) ** 2)


def run(values_at):
    """values_at: list of (time, value) handled by the chip in this run -> one noisy power trace"""
    tr = 2.0 + rng.normal(0, 0.35, T.size)
    for t0, v in values_at:
        tr += bump(t0, 0.45 * hw(v))
    return tr


def save(fig, name):
    fig.savefig(os.path.join(OUT, name), dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("wrote", name)


def lane(name, title, make_fixed, make_random, marks):
    n = 3000
    fx = np.array([make_fixed() for _ in range(n)])
    rd = np.array([make_random() for _ in range(n)])
    fig, axs = plt.subplots(1, 2, figsize=(5.6, 1.85), gridspec_kw={"width_ratios": [1, 1]})
    ax = axs[0]
    for i in range(4):
        ax.plot(T, fx[i], color=NAVY, lw=0.8, alpha=0.75)
    ax.set_title("4 single runs, secret = 7", loc="left")
    ax.set_yticks([]); ax.set_xticks([]); ax.set_xlabel("time"); ax.set_ylabel("power")
    ax = axs[1]
    ax.plot(T, rd.mean(0), color=GREY, lw=2.2, label="random secrets")
    ax.plot(T, fx.mean(0), color=NAVY, lw=1.6, ls="--", label="fixed secret 7")
    ax.set_title(f"Average of {n:,} runs per group", loc="left")
    ax.set_yticks([]); ax.set_xticks([]); ax.set_xlabel("time")
    for t0, txt, dx, dy in marks:
        ax.annotate(txt, (t0, fx.mean(0)[t0]), xytext=(t0 + dx, fx.mean(0)[t0] + dy), fontsize=8.5, color=INK,
                    arrowprops=dict(arrowstyle="-", color=INK, lw=0.7))
    ax.legend(frameon=False, fontsize=8, loc="upper left", bbox_to_anchor=(0, 1.0), ncol=2,
              handlelength=1.6, columnspacing=0.8)
    lo, hi = min(fx.mean(0).min(), rd.mean(0).min()), max(fx.mean(0).max(), rd.mean(0).max())
    ax.set_ylim(lo - 0.3, hi + 1.6)
    fig.text(0.995, -0.02, "simulated", ha="right", fontsize=7.5, color=GREY)
    fig.tight_layout(w_pad=1.0)
    save(fig, name)


# ---- unprotected: the secret itself is handled at t = 40
lane("fig_flow_unprotected.png", "Unprotected",
     lambda: run([(40, 7)]),
     lambda: run([(40, rng.integers(0, Q))]),
     [(40, "gap = leak", 9, 0.9)])

# ---- masked: two random shares handled at t = 28 and t = 52; never the secret itself


def masked(secret):
    a = rng.integers(0, Q)
    return run([(28, a), (52, (secret - a) % Q)])


lane("fig_flow_masked.png", "Masked",
     lambda: masked(7),
     lambda: masked(rng.integers(0, Q)),
     [(28, "share A", -24, -0.2), (52, "share B:\nno gap", 7, -0.6)])

# ---- TVLA vs CPA concept figure
fig, axs = plt.subplots(1, 2, figsize=(6.4, 2.35))
ax = axs[0]
n = 4000
fixed = rng.normal(0.25, 1.0, n)
rand = rng.normal(0.0, 1.0, n)
bins = np.linspace(-4, 4, 41)
ax.hist(rand, bins, color=GREY, alpha=0.75, label="random group")
ax.hist(fixed, bins, histtype="step", color=NAVY, lw=1.6, label="fixed group")
ax.set_title("TVLA: do two groups differ?", loc="left")
ax.set_xlabel("power at one moment"); ax.set_yticks([])
ax.legend(frameon=False, fontsize=8, loc="upper left")
ax.text(4, ax.get_ylim()[1] * 0.55, "no model\nneeded", ha="right", fontsize=8.5, color=INK)
ax = axs[1]
m = 300
true_hw = rng.binomial(8, 0.5, m)
power = 0.35 * true_hw + rng.normal(0, 0.8, m)
wrong_hw = rng.binomial(8, 0.5, m)
ax.scatter(true_hw + rng.uniform(-0.15, 0.15, m), power, s=9, color=RUST, alpha=0.55, label="right key guess")
ax.scatter(wrong_hw + 9.5 + rng.uniform(-0.15, 0.15, m), power, s=9, color=GREY, alpha=0.55, label="wrong guess")
for off, hwv, col in ((0, true_hw, RUST), (9.5, wrong_hw, GREY)):
    r = np.corrcoef(hwv, power)[0, 1]
    ax.text(off + 4, power.max() + 0.5, f"r = {r:.2f}", ha="center", fontsize=9, color=INK)
ax.set_xticks([4, 13.5], ["guess = right key", "guess = wrong key"])
ax.set_ylim(power.min() - 0.3, power.max() + 1.2)
ax.set_title("CPA: which key guess fits a model?", loc="left")
ax.set_ylabel("power"); ax.set_yticks([])
ax.set_xlabel("predicted Hamming weight under each guess", fontsize=8.5)
fig.text(0.995, -0.03, "simulated", ha="right", fontsize=7.5, color=GREY)
fig.tight_layout(w_pad=1.5)
save(fig, "fig_tvla_vs_cpa.png")

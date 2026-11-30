# Re-analysis findings – 16 Nov 2026

Scripts: `scripts/tvla_orders.py`, `scripts/profiled_eval.py`, `scripts/label_explorer.py`.
`tvla_orders.py` was checked against `scipy.stats.ttest_ind` (Welch) on the CBD file:
max difference 1e-11 at first and second order.

## RQ1 + RQ4: fixed-vs-random TVLA, first and second order (|t| > 4.5)

Raw int8 samples, Welch t; 2nd order = centred square (Schneider & Moradi 2015).
"Replicated" = flagged with the same sign in both halves of the recording.

| Block | Design | Traces/group | 1st max\|t\| | 1st flagged samples (cycles) | replicated | 2nd max\|t\| | 2nd flagged (replicated) |
|---|---|---|---|---|---|---|---|
| Full ML-KEM-512 | unprotected | 10,000 | 17.9 | 64 (41 of 2,860) | 26 | 5.7 | 3 (0) |
| Full ML-KEM-512 | masked | 100,000 | 3.4 | 0 | 0 | 4.3 | 0 |
| Decoder | unprotected | 10,000 | 33.4 | 446 (116 of 264) | 228 | 10.5 | 108 (31) |
| Decoder | masked | 1,000,000 | 2.6 | 0 | 0 | 2.8 | 0 |
| CBD sampler | unprotected | 10,000 | 17.4 | 179 (39 of 59) | 80 | 5.7 | 6 (0) |
| CBD sampler | masked | 1,000,000 | 3.6 | 0 | 0 | 4.0 | 0 |
| Comparison | unprotected | 10,000 | 90.4 | 834 (169 of 367) | 515 | 178.6 | 372 (229) |
| Comparison | masked | 1,000,000 | 3.5 | 0 | 0 | 2.8 | 0 |

Masked files at the matched 10,000 traces/group: also 0 flagged at both orders.
Detectable effect at 1,000,000 traces/group (|t| = 4.5, power 0.95): d = 6.145 * sqrt(2/1e6) = 0.0087.
At 100,000 (full design): d = 0.027.

RQ1: H0 rejected for all four unprotected blocks. Note: the report's "64 of 2,860 cycles"
is 64 samples in 41 cycles.
RQ4: masking removed all detectable first- AND second-order leakage in all four blocks,
with 10x-100x more traces than the unprotected tests. (Not proof of security:
higher-order or multivariate leakage was not tested.)

## RQ2 / RQ3: profiled attacks, evaluated on independent trials

Random group (different secret each trace), 80/20 split, POIs chosen on the profiling
set only (20 by 1st-order SNR + 20 by 2nd-order SNR). Label = HW of the target byte.
PI = perceived information (bits/trace); > 0 means the model learned something.

| File (byte) | Template acc / baseline | Template PI [95% CI] | MLP PI [95% CI] | perm. p | McNemar p | fixed-group rank (perm. p) |
|---|---|---|---|---|---|---|
| CBD unprot (0) | 0.273 / 0.271 | -0.092 [-0.154, -0.034] | -0.143 [-0.200, -0.084] | 1.00 | 0.24 | 1/9 (p = 0.30) |
| Comparison unprot (12) | 0.255 / 0.269 | -0.058 [-0.116, -0.007] | -0.044 [-0.096, +0.001] | 1.00 | 0.77 | 6/9 (p = 0.88) |
| Decoder unprot (0) | 0.262 / 0.279 | -0.053 [-0.101, -0.003] | -0.040 [-0.082, +0.005] | 1.00 | 0.36 | 6/9 (p = 0.97) |
| Full unprot (767) | 0.278 / 0.280 | -0.037 [-0.091, +0.012] | -0.030 [-0.075, +0.009] | 1.00 | 0.02* | 3/9 (p = 0.42) |

*both models at chance; the difference is between two non-learning models.

No model extracts information about HW(target byte) from single traces. The earlier
"GE = 1, SR = 100%" results are one trial each (one fixed secret per file); a
shuffled-label control reproduces confident "wins" (sca_attacks.py pipeline), and the
CBD win is not significant against shuffled labels (p = 0.30).

## Why the attacks fail although TVLA leaks strongly
Input layouts match FIPS 203: CBD = 6 bytes = 8 x 6-bit noise coefficients (eta = 3);
decoder = 12 bytes = 8 x 12-bit coefficients; comparison = 2 x 12 bytes (first half
constant in the random group). Max |Pearson r| between HW(input byte) and power
(10,000 traces): decoder 0.074 (all 12 bytes above the null), comparison 0.106,
CBD 0.051 (3 of 6 bytes), full design 0.049 (2 of 64 = chance).
r of 0.05-0.1 means one byte's HW explains < 1% of the power variance, so 9-class
single-trace classification cannot work; coefficient-level labels (label_explorer.py)
were not clearly stronger. TVLA's large |t| comes from the fixed-vs-random difference
in the whole processing, not from one byte.

Suggested wording: leakage is clearly present (RQ1) but no tested label/model turned it
into secret recovery (RQ2); ML did not outperform templates, both at chance (RQ3);
masking removed all detectable 1st/2nd-order leakage (RQ4).

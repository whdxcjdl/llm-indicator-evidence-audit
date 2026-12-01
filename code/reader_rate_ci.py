"""Tier-weighted reader locatable rate and its interval (round-2 double-coded sample).
Strata: tier sizes N_h (458 source-available records) and round-2 sample sizes n_h.
'Y' counts per annotator; 'U' and 'N' both count as not locatable (conservative)."""
import numpy as np
rng = np.random.default_rng(20261127)
N = np.array([50, 145, 149, 82, 16, 16])
n = np.array([12, 16, 15, 17, 7, 9])
Y = {'A': np.array([12, 16, 15, 14, 5, 6]), 'B': np.array([12, 16, 15, 16, 6, 7])}
def point(y):
    return (N * y / n).sum() / N.sum()
for k, y in Y.items():
    p = point(y)
    # stratified nonparametric bootstrap (resample items within each tier)
    B = 20000
    draws = np.empty(B)
    for b in range(B):
        yb = rng.binomial(n, y / n)
        draws[b] = point(yb)
    lo, hi = np.percentile(draws, [2.5, 97.5])
    # Bayesian stratified interval with Jeffreys priors
    dj = np.empty(B)
    for b in range(B):
        pb = rng.beta(y + 0.5, n - y + 0.5)
        dj[b] = (N * pb).sum() / N.sum()
    jl, jh = np.percentile(dj, [2.5, 97.5])
    print(k, 'point %.1f%%' % (100 * p),
          'bootstrap [%.1f, %.1f]' % (100 * lo, 100 * hi),
          'Jeffreys [%.1f, %.1f]' % (100 * jl, 100 * jh))

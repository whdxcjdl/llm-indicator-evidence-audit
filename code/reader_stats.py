# -*- coding: utf-8 -*-
"""Recompute the human-reader results from the de-identified label tables.

Inputs (labels only, no text):
  data_public/reader_queue_labels.csv       qid, reader_A, reader_B, adjudicated_final
  data_public/reader_relational_labels.csv  pid, reader_judgment

Reproduces, for the 102-record certification-queue semantic double-coding:
  - round-1 independent agreement / Cohen's kappa / Gwet's AC1 (three-level and
    binary reversal), with 10,000-sample bootstrap intervals (seed 707);
  - the adjudicated consensus distribution (87 faithful / 14 partial / 1 reversal);
and for the 87 relational-flag pairs: reader-confirmed precision with Wilson intervals.

Run from the repository root:  python code/reader_stats.py
"""
import os, json
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
rng = np.random.default_rng(707)


def stats(x, y, cats):
    po = float(np.mean(x == y))
    pe_k = sum(np.mean(x == c) * np.mean(y == c) for c in cats)
    kappa = (po - pe_k) / (1 - pe_k) if pe_k < 1 else float("nan")
    q = len(cats)
    pc = [(np.mean(x == c) + np.mean(y == c)) / 2 for c in cats]
    pe_g = (1 / (q - 1)) * sum(p * (1 - p) for p in pc)
    ac1 = (po - pe_g) / (1 - pe_g) if pe_g < 1 else float("nan")
    return po, kappa, ac1


def ci(v):
    return [round(float(np.nanpercentile(v, 2.5)), 3), round(float(np.nanpercentile(v, 97.5)), 3)]


def boot(x, y, cats, n=10000):
    P, K, G = [], [], []
    for _ in range(n):
        idx = rng.integers(0, len(x), len(x))
        p_, k_, g_ = stats(x[idx], y[idx], cats)
        P.append(p_); K.append(k_); G.append(g_)
    return ci(P), ci(K), ci(G)


def wilson(k, n, z=1.96):
    if n == 0:
        return [float("nan"), float("nan")]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * (c - h), 1), round(100 * (min(1.0, c + h)), 1)]


def main():
    q = pd.read_csv(os.path.join(ROOT, "data_public", "reader_queue_labels.csv"))
    a = q["reader_A"].to_numpy()
    b = q["reader_B"].to_numpy()
    f = q["adjudicated_final"].to_numpy()
    CATS = ["faithful", "partial", "reversal"]

    po3, k3, g3 = stats(a, b, CATS)
    cp3, ck3, cg3 = boot(a, b, CATS)
    ra = np.where(a == "reversal", "rev", "ok")
    rb = np.where(b == "reversal", "rev", "ok")
    po2, k2, g2 = stats(ra, rb, ["ok", "rev"])
    cp2, ck2, cg2 = boot(ra, rb, ["ok", "rev"])

    n = len(f)
    faithful = int((f == "faithful").sum())
    partial = int((f == "partial").sum())
    reversal = int((f == "reversal").sum())

    rel = pd.read_csv(os.path.join(ROOT, "data_public", "reader_relational_labels.csv"))
    N = len(rel)
    confirmed = int((rel["reader_judgment"] != "no").sum())
    strict = int((rel["reader_judgment"] == "match").sum())

    out = {
        "queue_n": n,
        "round1_3cat": {"agreement": round(po3, 3), "ci": cp3,
                        "kappa": round(k3, 3), "kappa_ci": ck3,
                        "AC1": round(g3, 3), "AC1_ci": cg3},
        "round1_binary_reversal": {"agreement": round(po2, 3), "ci": cp2,
                                   "kappa": round(k2, 3), "kappa_ci": ck2,
                                   "AC1": round(g2, 3), "AC1_ci": cg2},
        "consensus": {"faithful": faithful, "partial": partial, "reversal": reversal,
                      "faithful_or_partial": faithful + partial,
                      "faithful_or_partial_pct": round(100 * (faithful + partial) / n, 1),
                      "reversal_pct": round(100 * reversal / n, 1)},
        "relational_n": N,
        "relational_confirmed": confirmed,
        "relational_precision_pct": round(100 * confirmed / N, 1),
        "relational_precision_wilson": wilson(confirmed, N),
        "relational_strict": strict,
        "relational_strict_pct": round(100 * strict / N, 1),
        "relational_strict_wilson": wilson(strict, N),
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

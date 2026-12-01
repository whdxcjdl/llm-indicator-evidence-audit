# -*- coding: utf-8 -*-
"""Audit the Doubao regenerated reference library: locate each evidence string
in its cited public provision and assign an evidence tier, using the paper's
fixed normalization, character 3-gram containment C, and longest-common-substring
ratio Lambda. Expect every record to be verbatim (V=1 or Lambda>=0.95) -> E1."""
import json, re, os, unicodedata, csv

SRC = r'F:\水利安全监管项目\小论文\dataset_sci1\sources_public'
HERE = os.path.dirname(__file__)
LIB = r'F:\水利安全监管项目\小论文\改写版\Apply Science\投稿材料\复现材料_按审稿意见\C06_可复现性\regen_reference_library.json'


def norm(s):
    s = unicodedata.normalize('NFKC', s or '')
    s = re.sub(r'&[a-zA-Z]+;', '', s)   # strip html entities (&emsp; &nbsp; ...)
    s = re.sub(r'\s+', '', s)           # drop all whitespace
    return s


def grams(s, n=3):
    s = norm(s)
    return set(s[i:i + n] for i in range(len(s) - n + 1)) if len(s) >= n else {s}


def containment(e, t):
    ge = grams(e)
    return len(ge & grams(t)) / len(ge) if ge else 0.0


def lcs_ratio(e, t):
    a, b = norm(e), norm(t)
    if not a:
        return 0.0
    # longest common substring length / len(e)
    dp = [0] * (len(b) + 1)
    best = 0
    for i in range(1, len(a) + 1):
        prev = 0
        for j in range(1, len(b) + 1):
            cur = dp[j]
            dp[j] = prev + 1 if a[i - 1] == b[j - 1] else 0
            best = max(best, dp[j])
            prev = cur
    return best / len(a)


def tier(V, lam, cov):
    if V == 1 or lam >= 0.95:
        return 'E1_verbatim'
    if lam >= 0.60 and cov >= 0.70:
        return 'E2_near_verbatim'
    if cov >= 0.70:
        return 'E3_condensed_grounded'
    if cov >= 0.45:
        return 'E4_paraphrase_review'
    if cov >= 0.35:
        return 'E5_weak_or_drift'
    return 'E6_unsupported'


# load public clause texts
def load_clause(doc, art):
    p = os.path.join(SRC, doc + '.json')
    d = json.load(open(p, encoding='utf-8'))
    for c in d['clauses']:
        if c.get('no') == art:
            return c.get('text', '')
    return ''


lib = json.load(open(LIB, encoding='utf-8'))
rows = []
print(f"{'id':<9}{'doc/art':<30}{'C':>6}{'Lambda':>8}{'V':>3}  tier")
print('-' * 70)
for r in lib:
    clause = load_clause(r['source_doc'], r['article_ref'])
    e, t = r['evidence_quote'], clause
    cov = containment(e, t)
    lam = lcs_ratio(e, t)
    V = 1 if norm(e) in norm(t) else 0
    tr = tier(V, lam, cov)
    rows.append({**{k: r[k] for k in ('record_id', 'source_doc', 'article_ref', 'pmee', 'indicator_name')},
                 'evidence_quote': e, 'matched_article_text': clause,
                 'cov_best': round(cov, 4), 'lcs_ratio': round(lam, 4),
                 'verbatim': V, 'evidence_tier_v2': tr})
    tag = f"{r['source_doc'][:10]}/{r['article_ref']}"
    print(f"{r['record_id']:<9}{tag:<30}{cov:>6.3f}{lam:>8.3f}{V:>3}  {tr}")

all_e1 = all(x['evidence_tier_v2'] == 'E1_verbatim' for x in rows)
print('\nALL E1 (verbatim):', all_e1, '| n =', len(rows))

out = os.path.join(os.path.dirname(LIB), 'regen_reference_scored.csv')
with open(out, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader(); w.writerows(rows)
print('saved', os.path.basename(out))

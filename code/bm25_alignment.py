"""Independent article alignment with BM25 (E3-C, reviewer 2 point 2).
For every source-available record, the clauses of the cited file are ranked by BM25 over character
bigrams (k1=1.5, b=0.75, query = evidence sentence, same normalisation as the audit). The
self-reported article is compared with the top-ranked clause. Containment is not used anywhere.
Run from this folder:  python bm25_alignment.py
"""
import glob, html, json, math, re, sys
from collections import Counter
import pandas as pd
sys.stdout.reconfigure(encoding='utf8')
BASE = r'F:\水利安全监管项目\小论文\dataset_sci1'
PUNCT = re.compile(r'[\s\u3000\u00a0《》<>（）()\[\]【】“”\'\",，。.；;：:、！!？?·—\-～~/]+')
def norm_text(s):
    s = html.unescape(str(s or '')).replace('\u00a0', '').replace('\u3000', '')
    return PUNCT.sub('', s)
DIG = '零一二三四五六七八九'
def norm_article(s):
    s = re.sub(r'\s+', ' ', str(s or '')).strip().translate(str.maketrans('０１２３４５６７８９', '0123456789'))
    m = re.fullmatch(r'第([0-9]{1,3})([条章节款]?)', s)
    if not m:
        return s
    n = int(m.group(1)); suf = m.group(2) or ''
    if n < 10: cn = DIG[n]
    elif n < 20: cn = '十' + (DIG[n % 10] if n % 10 else '')
    elif n < 100: cn = DIG[n // 10] + '十' + (DIG[n % 10] if n % 10 else '')
    else: cn = str(n)
    return '第' + cn + suf
def grams(s, n=2):
    return [s] if len(s) < n else [s[i:i + n] for i in range(len(s) - n + 1)]
def bm25(query, docs, k1=1.5, b=0.75):
    dt = [grams(norm_text(d)) for d in docs]
    N = len(dt); avg = sum(map(len, dt)) / N
    df = Counter(g for t in dt for g in set(t))
    q = set(grams(norm_text(query)))
    out = []
    for t in dt:
        c = Counter(t); s = 0.0
        for g in q:
            if g in c:
                idf = math.log(1 + (N - df[g] + 0.5) / (df[g] + 0.5))
                s += idf * c[g] * (k1 + 1) / (c[g] + k1 * (1 - b + b * len(t) / avg))
        out.append(s)
    return out
x = pd.read_csv(BASE + r'\evidence_validation_with_tier_v2.csv')
x = x[~x.evidence_tier_v2.isin(['E0_source_missing', 'not_regulatory'])].copy()
corp = {}
for f in glob.glob(BASE + r'\sources_public\*.json'):
    if f.endswith('manifest.json'):
        continue
    d = json.load(open(f, encoding='utf8'))
    corp[d['source_doc']] = d['clauses']
best, margin = [], []
for _, r in x.iterrows():
    cl = corp[r.source_doc]
    sc = bm25(r.evidence_quote, [c['text'] for c in cl])
    order = sorted(range(len(sc)), key=lambda i: -sc[i])
    best.append(norm_article(cl[order[0]]['no']))
    margin.append((sc[order[0]] - sc[order[1]]) / sc[order[0]] if len(order) > 1 and sc[order[0]] > 0 else 0)
x['bm25_no'] = best; x['bm25_margin'] = margin
x['cited'] = x.article_ref.map(norm_article)
x['agree'] = x.bm25_no == x.cited
x['loc'] = x.evidence_tier_v2.isin(['E1_verbatim', 'E2_near_verbatim', 'E3_condensed_grounded'])
print('records', len(x))
def rep(d, label):
    a, o = d[d.agree], d[~d.agree]
    print('%-34s agree n=%d locatable %.1f%% (%d) | not agree n=%d locatable %.1f%% (%d)' %
          (label, len(a), 100 * a['loc'].mean(), a['loc'].sum(), len(o), 100 * o['loc'].mean(), o['loc'].sum()))
rep(x, 'all 458')
pres = x[x.article_alignment.isin(['matched_cited_article', 'matched_other_article'])]
rep(pres, 'cited article present (n=%d)' % len(pres))
for m in (0.05, 0.10, 0.20):
    rep(pres[pres.bm25_margin >= m], 'present, BM25 margin >= %.2f' % m)
print('BM25 top clause equals containment-best clause:',
      int((x.bm25_no == x.matched_no.map(norm_article)).sum()), 'of', len(x))

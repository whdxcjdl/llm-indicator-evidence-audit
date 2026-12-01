# -*- coding: utf-8 -*-
"""Hard-negative check for the string-locatable tier (Table 9 of the paper).

Each verbatim citation is edited in a way a faithful citation must not survive:
  - negation / modal flip      (e.g. 不得 -> 应当)
  - subject swap               (e.g. 发电企业 -> 电网企业)
  - number change              (e.g. 三十日 -> 九十日)
and each verbatim citation is also scored against two other regulations drawn at random
(wrong-file negatives). For each class the script reports how many items each acceptance
rule lets through:
  (i)  containment rule: substring, or 3-gram containment >= 0.70, or LCS >= 0.95
  (ii) containment rule plus the coarse token guard (every negation, modal and number in
       the citation must also occur in the best-matching clause)

Inputs
  --evidence  CSV of verbatim evidence records with columns `evidence_quote` and
              `source_doc` (optional column `orig_order` fixes the record order, which
              determines the random draws). The raw evidence strings are restricted:
              run this on a local copy and publish only the aggregate counts it prints.
  --corpus    law_corpus_public.json (data_public/): clauses of the 45 regulations,
              one object per clause with `law`, `no`, `text`, `origin`.

Usage (from the repository root)
  python code/hard_negatives.py --evidence <restricted.csv>

The perturbation rules, thresholds and random seed follow the audit script that produced
the paper (_tools/sci1_factorial_check.py). That script draws the random negatives in two
passes: one pass of three draws per verbatim record for the calibration pool, then one
pass of three draws per record for the hard negatives. This file reproduces both passes so
the wrong-file counts match. Functions are copied rather than imported so the file stands alone.
"""
import argparse
import html
import json
import random
import re
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULT_CORPUS = ROOT / 'data_public' / 'law_corpus_public.json'

SEED = 20261012
CONTAIN_T = 0.70
LCS_T = 0.95

PUNCT = re.compile(r'[\s\u3000\u00a0《》<>（）()\[\]【】“”\'\"，,。.；;：:、！!？?·—\-～~/]+')
MODAL = re.compile(r'不得|禁止|严禁|不应|不能|不可|应当|必须|可以|不|未|应|须|可')
NUM = re.compile(r'([0-9]+|[零一二两三四五六七八九十百千]+)(?=日|天|个月|月|年|小时|分钟|次|人|万元|元|%)')
CN = {'零': 0, '一': 1, '二': 2, '两': 2, '三': 3, '四': 4, '五': 5, '六': 6,
      '七': 7, '八': 8, '九': 9, '十': 10, '百': 100, '千': 1000}

NEG_PAIRS = [('不得', '应当'), ('禁止', '允许'), ('严禁', '允许'), ('应当', '不得'), ('必须', '不得'), ('可以', '不得')]
SUBJ_PAIRS = [('发电企业', '电网企业'), ('电网企业', '发电企业'), ('建设单位', '施工单位'), ('施工单位', '建设单位'),
              ('大坝管理单位', '大坝主管部门'), ('大坝主管部门', '大坝管理单位'), ('国务院', '省级人民政府'),
              ('电力企业', '电力监管机构'), ('用人单位', '劳动者'), ('企业', '政府')]
CN_NUM_SWAP = {'二十': '五十', '三十': '九十', '十五': '九十', '六十': '九十', '十': '三十',
               '一': '五', '二': '五', '三': '五', '四': '五', '五': '三', '六': '三', '七': '三', '八': '三', '九': '三'}


def clean(s):
    if s is None or (isinstance(s, float) and np.isnan(s)):
        return ''
    return re.sub(r'\s+', ' ', str(s).replace('\u3000', ' ').strip())


def canon(s):
    s = clean(s)
    s = s.replace('中华人民共和国', '')
    return re.sub(r'[《》<>（）()\[\]【】,，。；;：:、\s-]', '', s)


def ngrams(s, n=3):
    s = canon(s)
    if not s:
        return set()
    if len(s) <= n:
        return {s}
    return {s[i:i + n] for i in range(len(s) - n + 1)}


def norm_text(s):
    s = html.unescape(str(s or ''))
    s = s.replace('\u00a0', '').replace('\u3000', '')
    return PUNCT.sub('', s)


def containment(a, b):
    return len(a & b) / len(a) if a else 0.0


def cn2num(s):
    if s.isdigit():
        return int(s)
    if not s or any(c not in CN for c in s):
        return None
    if s == '十':
        return 10
    if s.startswith('十'):
        s = '一' + s
    total, cur = 0, 0
    for ch in s:
        v = CN[ch]
        if v >= 10:
            cur = (cur or 1) * v
            total += cur
            cur = 0
        else:
            cur = v
    return total + cur


def modalset(t):
    return set(MODAL.findall(norm_text(t)))


def numset(t):
    return {cn2num(x) for x in NUM.findall(norm_text(t)) if cn2num(x) is not None}


def guard_ok(ev, best_text):
    return modalset(ev) <= modalset(best_text) and numset(ev) <= numset(best_text)


def flip_negation(s):
    for a, b in NEG_PAIRS:
        if a in s:
            return s.replace(a, b, 1)
    return None


def swap_subject(s):
    for a, b in SUBJ_PAIRS:
        if a in s:
            return s.replace(a, b, 1)
    return None


def change_number(s):
    m = re.search(r'([0-9]+)(?=日|天|个月|月|年|小时|分钟|次|人|万元|元|%)', s)
    if m:
        return s[:m.start()] + str(int(m.group(1)) * 3 + 1) + s[m.end():]
    m = re.search(r'(二十|三十|十五|六十|十|[一二三四五六七八九])(?=日|天|个月|月|年|小时|次|人|万元)', s)
    if m:
        return s[:m.start()] + CN_NUM_SWAP[m.group(1)] + s[m.end():]
    return None


def lcs_ratio(a, b):
    if not a or not b:
        return 0.0
    m = SequenceMatcher(None, a, b, autojunk=False).find_longest_match(0, len(a), 0, len(b))
    return m.size / len(a)


def load_corpus(path):
    """Return {law: [clause_text, ...]} in the order of the corpus file, duplicates removed."""
    laws = {}
    seen = set()
    for o in json.loads(Path(path).read_text(encoding='utf-8')):
        law, no, text = clean(o['law']), clean(o.get('no')), clean(o['text'])
        if not text or (law, no, text) in seen:
            continue
        seen.add((law, no, text))
        laws.setdefault(law, []).append(text)
    return laws


def score(ev, clauses):
    """Best-matching clause of one regulation for evidence `ev` (by 3-gram containment)."""
    ev_n, eng = norm_text(ev), ngrams(ev)
    texts_n = [norm_text(t) for t in clauses]
    sub = bool(ev_n) and any(ev_n in t for t in texts_n)
    covs = [containment(eng, ngrams(t)) for t in clauses]
    k = int(np.argmax(covs)) if covs else 0
    cov = covs[k] if covs else 0.0
    lcs = lcs_ratio(ev_n, texts_n[k]) if texts_n else 0.0
    return {'sub': sub, 'cov': cov, 'lcs': lcs, 'best': clauses[k] if clauses else ''}


def accept(s, rule):
    base = s['sub'] or s['cov'] >= CONTAIN_T or s['lcs'] >= LCS_T
    if rule == 'containment':
        return base
    if rule == 'containment+guard':
        return s['sub'] or (base and guard_ok(s['ev'], s['best']))
    raise ValueError(rule)


def run(evidence_csv, corpus_path):
    rng = random.Random(SEED)
    corpus = load_corpus(corpus_path)
    df = pd.read_csv(evidence_csv, encoding='utf-8-sig')
    if 'orig_order' in df.columns:
        df = df.sort_values('orig_order', kind='stable')
    df = df.reset_index(drop=True)
    names = sorted(df['source_doc'].unique())
    missing = [n for n in names if n not in corpus]
    if missing:
        raise SystemExit('regulations not in corpus: %s' % missing)

    # verbatim positives (verbatim after normalisation within the cited regulation)
    pos = []
    for r in df.itertuples():
        s = score(r.evidence_quote, corpus[r.source_doc])
        if s['sub']:
            s.update({'ev': clean(r.evidence_quote), 'law': r.source_doc})
            pos.append(s)

    # first pass of draws: calibration pool (not reported here, but it advances the generator)
    for s in pos:
        rng.sample([x for x in names if x != s['law']], 3)

    perturbed = {'否定/情态翻转': [], '主体互换': [], '数值改动': []}
    for s in pos:
        for kind, fn in [('否定/情态翻转', flip_negation), ('主体互换', swap_subject), ('数值改动', change_number)]:
            e2 = fn(s['ev'])
            if e2 and e2 != s['ev']:
                t = score(e2, corpus[s['law']])
                t['ev'] = e2
                perturbed[kind].append(t)

    # second pass of draws: wrong-file negatives
    wrong = []
    for s in pos:
        others = [x for x in names if x != s['law']]
        for lw in rng.sample(others, 3):
            t = score(s['ev'], corpus[lw])
            t['ev'] = s['ev']
            wrong.append(t)
    perturbed['错文件'] = wrong

    table = {}
    for kind, items in perturbed.items():
        n = len(items)
        table[kind] = {'n': n}
        for rule in ('containment', 'containment+guard'):
            k = sum(accept(t, rule) for t in items)
            table[kind][rule] = {'accepted': k, 'rate_pct': round(100 * k / n, 1) if n else None}
    return {'n_positive_verbatim': len(pos), 'n_regulations': len(names), 'table': table}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--evidence', required=True, help='CSV with evidence_quote and source_doc (restricted)')
    ap.add_argument('--corpus', default=str(DEFAULT_CORPUS), help='law corpus JSON (default: data_public/law_corpus_public.json)')
    args = ap.parse_args()
    print(json.dumps(run(args.evidence, args.corpus), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

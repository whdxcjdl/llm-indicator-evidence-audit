# -*- coding: utf-8 -*-
"""Meaning-sensitive token check on the string-locatable tier (editor comment 2; Reviewer 2 point 3).

A string-locatable record (E1-E3) is flagged when the evidence carries a negation word, a modal, or a
number that the best-matching provision does not. Modal and negation words are matched by FORM, so a
shortened modal (应) differs from its full form (应当); this reproduces the blunt check in Table 8.
The revision Reviewer 2 asked for is to map the shortened modal to its full form first and rerun. We
report both the blunt count and the count after mapping, and list the flagged queue records.
Standard library + pandas only.
"""
import glob, html, json, re, sys
import pandas as pd
sys.stdout.reconfigure(encoding='utf8')
BASE = r'F:\水利安全监管项目\小论文\dataset_sci1'
OUT = r'F:\水利安全监管项目\小论文\改写版\Apply Science\投稿材料\审核脚本'
PUNCT = re.compile(r'[\s\u3000\u00a0《》<>（）()\[\]【】“”\'\",，。.；;：:、！!？?·—\-～~/]+')
def nt(s):
    s = html.unescape(str(s or '')).replace('\u00a0', '').replace('\u3000', '')
    return PUNCT.sub('', s)
def na(s):
    s = re.sub(r'\s+', ' ', str(s or '')).strip()
    m = re.fullmatch(r'第([0-9]{1,3})([条章节款]?)', s)
    return s if not m else '第' + str(int(m.group(1))) + (m.group(2) or '')

# form markers, applied longest-first so 应当 is consumed before 应
MODAL_MARK = [('应当', 'Ⓐ'), ('必须', 'Ⓜ'), ('不得', 'Ⓝ'), ('严禁', 'Ⓕ'), ('禁止', 'Ⓕ'),
              ('可以', 'Ⓟ'), ('应', 'ⓐ'), ('须', 'ⓜ'), ('可', 'ⓟ')]
NEG_MARK = [('不得', 'Ⓝ'), ('不再', 'Ⓡ'), ('严禁', 'Ⓕ'), ('禁止', 'Ⓕ'), ('未', 'Ⓤ'), ('不', 'ⓝ')]
MERGE = {'ⓐ': 'Ⓐ', 'ⓜ': 'Ⓜ', 'ⓟ': 'Ⓟ'}  # map short modal form onto full form
def mark(s, marks):
    for frm, to in marks:
        s = s.replace(frm, to)
    return s
def tokens(raw, normalize):
    s = mark(mark(nt(raw), MODAL_MARK), NEG_MARK)
    if normalize:
        for a, b in MERGE.items():
            s = s.replace(a, b)
    modal_neg = set(ch for ch in s if ch in 'ⒶⓂ Ⓝ Ⓕ Ⓟ ⓐ ⓜ ⓟ Ⓡ Ⓤ ⓝ'.replace(' ', ''))
    numbers = set(re.findall(r'[0-9]+(?:\.[0-9]+)?|[一二三四五六七八九十百千万零两]+', nt(raw)))
    return modal_neg, numbers, s

x = pd.read_csv(BASE + r'\evidence_validation_with_tier_v2.csv')
loc = x[x.evidence_tier_v2.isin(['E1_verbatim', 'E2_near_verbatim', 'E3_condensed_grounded'])].copy()
corp = {}
for f in glob.glob(BASE + r'\sources_public\*.json'):
    if f.endswith('manifest.json'):
        continue
    d = json.load(open(f, encoding='utf8'))
    corp[d['source_doc']] = {na(c['no']): c['text'] for c in d['clauses']}

def run(df, normalize):
    flags = []
    for _, r in df.iterrows():
        prov = corp.get(r.matched_law, {}).get(na(r.matched_no), '')
        if not prov:
            continue
        em, en, _ = tokens(r.evidence_quote, normalize)
        pm, pn, pmarked = tokens(prov, normalize)
        reason = []
        for t in em - pm:
            reason.append('modal/neg:' + t)
        for t in en - pn:
            reason.append('num:' + t)
        if reason:
            flags.append((r.row_id, r.evidence_tier_v2, ';'.join(reason)))
    return flags

for norm in (False, True):
    fl = run(loc, norm)
    print(('after modal mapping' if norm else 'blunt (form-aware)'), 'flagged', len(fl), 'of', len(loc))

fl = run(loc, True)
df = pd.DataFrame(fl, columns=['row_id', 'tier', 'reason'])
df.to_csv(OUT + r'\semantic_coarse_flags_344.csv', index=False, encoding='utf-8-sig')

# which flagged records are in the procedural queue (library B, has formula, data grade D0/D1)
cp = pd.read_csv(BASE + r'\certification_path_v2.csv')
print('certification_path_v2 columns:', list(cp.columns)[:20])

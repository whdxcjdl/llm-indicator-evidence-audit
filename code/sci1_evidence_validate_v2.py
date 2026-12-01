"""证据校验 v2：修正度量与规范化，重算证据层级。

与 v1 的两处差异：
  1. 逐字判定前对正文与证据做统一规范化（HTML 实体、空白、标点），消除格式导致的漏配。
  2. 相似度由 Jaccard 改为覆盖度 containment 与最长公共子串占比。Jaccard 受条款长度惩罚，
     对凝练引用系统性低估（校准集上逐字子串的 Jaccard 中位数仅 0.24）。
同时输出条号对齐状态与版本漂移候选标记。
"""
import html
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding='utf-8')
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'dataset_sci1'
sys.path.append(str(ROOT / '_tools'))
from sci1_evidence_cluster import clean, jaccard, load_clauses, match_law, ngrams, norm_article  # noqa: E402

PUNCT = re.compile(r'[\s\u3000\u00a0《》<>（）()\[\]【】“”\'\"，,。.；;：:、！!？?·—\-～~/]+')


def norm_text(s):
    s = html.unescape(str(s or ''))
    s = s.replace('\u00a0', '').replace('\u3000', '')
    return PUNCT.sub('', s)


def containment(a, b):
    return len(a & b) / len(a) if a else 0.0


def lcs_ratio(ev_n, txt_n):
    if not ev_n or not txt_n:
        return 0.0
    m = SequenceMatcher(None, ev_n, txt_n, autojunk=False).find_longest_match(0, len(ev_n), 0, len(txt_n))
    return m.size / len(ev_n)


def tier(cov, lcs, ucov, verbatim):
    if verbatim or lcs >= 0.95:
        return 'E1_verbatim'
    if lcs >= 0.60 and cov >= 0.70:
        return 'E2_near_verbatim'
    if cov >= 0.70:
        return 'E3_condensed_grounded'
    if cov >= 0.45:
        return 'E4_paraphrase_review'
    if cov >= 0.35 or ucov >= 0.50:
        return 'E5_weak_or_drift'
    return 'E6_unsupported'


def main():
    reg = pd.read_csv(OUT / 'register_clean.csv', encoding='utf-8-sig')
    clauses = load_clauses()
    clauses['text_norm'] = clauses['text'].map(norm_text)
    by_law = {k: g.reset_index(drop=True) for k, g in clauses.groupby('law')}
    law_union = {k: (set().union(*g['text_ng']) if len(g) else set()) for k, g in clauses.groupby('law')}
    laws_tbl = clauses[['law', 'law_canon']].drop_duplicates()

    rows = []
    for _, r in reg.iterrows():
        base = {'row_id': r['row_id'], 'source_lib': r['source_lib'], 'source_type': r['source_type'],
                'indicator_name': r.get('indicator_name'), 'pmee': r.get('pmee'),
                'business_domain': r.get('business_domain'), 'source_doc': r.get('source_doc'),
                'article_ref': r.get('article_ref'), 'evidence_quote': clean(r.get('evidence_quote')),
                'formula_text': r.get('formula_text'), 'denominator': r.get('denominator'),
                'review_method': r.get('review_method')}
        if r['source_type'] != 'regulatory_indicator_library':
            rows.append({**base, 'evidence_tier_v2': 'not_regulatory', 'matched_law': '', 'matched_no': '',
                         'cov_best': 0.0, 'lcs_ratio': 0.0, 'jac_best': 0.0, 'union_cov': 0.0,
                         'article_alignment': '', 'version_drift_flag': False})
            continue
        ev = base['evidence_quote']
        if not ev:
            rows.append({**base, 'evidence_tier_v2': 'E_no_evidence', 'matched_law': '', 'matched_no': '',
                         'cov_best': 0.0, 'lcs_ratio': 0.0, 'jac_best': 0.0, 'union_cov': 0.0,
                         'article_alignment': '', 'version_drift_flag': False})
            continue
        law = match_law(r.get('source_doc'), laws_tbl)
        sub = by_law.get(law) if law else None
        if sub is None or sub.empty:
            rows.append({**base, 'evidence_tier_v2': 'E0_source_missing', 'matched_law': law or '', 'matched_no': '',
                         'cov_best': 0.0, 'lcs_ratio': 0.0, 'jac_best': 0.0, 'union_cov': 0.0,
                         'article_alignment': 'source_missing', 'version_drift_flag': False})
            continue

        ev_n = norm_text(ev)
        ev_ng = ngrams(ev)
        art = norm_article(r.get('article_ref'))
        art_present = bool(art) and bool((sub['no_norm'] == art).any())

        best = {'cov': -1.0, 'lcs': 0.0, 'jac': 0.0, 'no': '', 'verbatim': False}
        for _, c in sub.iterrows():
            cov = containment(ev_ng, c['text_ng'])
            if cov <= best['cov'] - 0.15:
                continue
            lcs = lcs_ratio(ev_n, c['text_norm'])
            verb = bool(ev_n) and ev_n in c['text_norm']
            score = (1.0 if verb else 0.0, cov + lcs)
            cur = (1.0 if best['verbatim'] else 0.0, best['cov'] + best['lcs'])
            if score > cur:
                best = {'cov': cov, 'lcs': lcs, 'jac': jaccard(ev_ng, c['text_ng']), 'no': c['no'], 'verbatim': verb}
        ucov = containment(ev_ng, law_union.get(law, set()))
        t = tier(best['cov'], best['lcs'], ucov, best['verbatim'])
        if not art:
            align = 'no_article_cited'
        elif not art_present:
            align = 'cited_article_absent'
        elif norm_article(best['no']) == art:
            align = 'matched_cited_article'
        else:
            align = 'matched_other_article'
        drift = t in ['E5_weak_or_drift', 'E6_unsupported'] and ucov >= 0.35
        rows.append({**base, 'evidence_tier_v2': t, 'matched_law': law, 'matched_no': best['no'],
                     'cov_best': round(best['cov'], 4), 'lcs_ratio': round(best['lcs'], 4),
                     'jac_best': round(best['jac'], 4), 'union_cov': round(ucov, 4),
                     'article_alignment': align, 'version_drift_flag': drift})

    d = pd.DataFrame(rows)
    d.to_csv(OUT / 'evidence_validation_v2.csv', index=False, encoding='utf-8-sig')

    ab = d[d['source_type'] == 'regulatory_indicator_library']
    avail = ab[~ab['evidence_tier_v2'].isin(['E0_source_missing', 'E_no_evidence'])]

    v1 = pd.read_csv(OUT / 'evidence_validation.csv', encoding='utf-8-sig')
    v1 = v1[v1['source_type'] == 'regulatory_indicator_library'][['row_id', 'evidence_status']]
    mg = ab.merge(v1, on='row_id', how='left')

    lines = ['# 证据校验 v2：度量修正后的结果\n']
    lines.append('修正两点：逐字判定前统一规范化（HTML 实体、空白、标点）；相似度由 Jaccard 改为覆盖度 `cov` 与最长公共子串占比 `lcs`。\n')
    lines.append('## 1 度量本身的失效证据\n')
    lines.append('在 v1 已判为逐字子串的记录上，Jaccard 中位数仅 0.24，低于 v1 自身的转述阈值 0.40。即 v1 的相似度分支对凝练引用不可用。\n')
    lines.append('## 2 A/B 库证据层级分布，v2\n')
    lines.append('| evidence_tier_v2 | n | 占全部 A/B | 占源文档可得 |')
    lines.append('|---|---:|---:|---:|')
    for k, n in ab['evidence_tier_v2'].value_counts().items():
        sh = 100 * n / len(avail) if k in set(avail['evidence_tier_v2']) else float('nan')
        lines.append('| %s | %d | %.1f%% | %s |' % (k, n, 100 * n / len(ab), ('%.1f%%' % sh) if sh == sh else '-'))
    lines.append('\n源文档可得记录数 %d，其中 E1+E2+E3 共 %d 条（%.1f%%），即证据可在被引文件中定位。\n'
                 % (len(avail), int(avail['evidence_tier_v2'].isin(['E1_verbatim', 'E2_near_verbatim', 'E3_condensed_grounded']).sum()),
                    100 * avail['evidence_tier_v2'].isin(['E1_verbatim', 'E2_near_verbatim', 'E3_condensed_grounded']).mean()))

    lines.append('## 3 v1 与 v2 交叉表\n')
    ct = pd.crosstab(mg['evidence_status'], mg['evidence_tier_v2'])
    lines.append('| v1 \\\\ v2 | ' + ' | '.join(ct.columns) + ' |')
    lines.append('|---' * (len(ct.columns) + 1) + '|')
    for idx, row in ct.iterrows():
        lines.append('| %s | %s |' % (idx, ' | '.join(str(int(x)) for x in row.values)))

    lines.append('\n## 4 条号对齐，源文档可得记录\n')
    lines.append('| article_alignment | n | 占比 |')
    lines.append('|---|---:|---:|')
    for k, n in avail['article_alignment'].value_counts().items():
        lines.append('| %s | %d | %.1f%% |' % (k, n, 100 * n / len(avail)))

    lines.append('\n## 5 版本漂移候选\n')
    lines.append('| matched_law | n_drift | n_avail | drift 率 |')
    lines.append('|---|---:|---:|---:|')
    for k, g in sorted(avail.groupby('matched_law'), key=lambda kv: -kv[1]['version_drift_flag'].sum()):
        if g['version_drift_flag'].sum() == 0:
            continue
        lines.append('| %s | %d | %d | %.1f%% |' % (k, int(g['version_drift_flag'].sum()), len(g), 100 * g['version_drift_flag'].mean()))

    lines.append('\n## 6 按文件的可定位率，源文档可得\n')
    lines.append('| matched_law | n | E1 | E2 | E3 | E4 | E5+E6 | E1-E3 占比 |')
    lines.append('|---|---:|---:|---:|---:|---:|---:|---:|')
    for k, g in sorted(avail.groupby('matched_law'), key=lambda kv: -len(kv[1])):
        c = g['evidence_tier_v2'].value_counts()
        g13 = sum(c.get(x, 0) for x in ['E1_verbatim', 'E2_near_verbatim', 'E3_condensed_grounded'])
        lines.append('| %s | %d | %d | %d | %d | %d | %d | %.1f%% |' % (
            k, len(g), c.get('E1_verbatim', 0), c.get('E2_near_verbatim', 0), c.get('E3_condensed_grounded', 0),
            c.get('E4_paraphrase_review', 0), c.get('E5_weak_or_drift', 0) + c.get('E6_unsupported', 0),
            100 * g13 / len(g)))

    (OUT / 'evidence_v2_summary.md').write_text('\n'.join(lines), encoding='utf-8')
    print(OUT / 'evidence_v2_summary.md')
    print('\n--- v2 tier over all A/B'); print(ab['evidence_tier_v2'].value_counts().to_string())
    print('\n--- v2 tier over source-available (n=%d)' % len(avail)); print(avail['evidence_tier_v2'].value_counts().to_string())
    print('\n--- article alignment'); print(avail['article_alignment'].value_counts().to_string())
    print('\n--- v1 x v2'); print(ct.to_string())


if __name__ == '__main__':
    main()

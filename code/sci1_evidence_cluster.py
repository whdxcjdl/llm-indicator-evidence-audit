import json
import re
import sys
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding='utf-8')
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'dataset_sci1'
OUT.mkdir(exist_ok=True)


def clean(s):
    if pd.isna(s):
        return ''
    s = str(s).replace('\u3000', ' ').strip()
    return re.sub(r'\s+', ' ', s)


def canon(s):
    s = clean(s)
    s = s.replace('中华人民共和国', '')
    s = re.sub(r'[《》<>（）()\[\]【】,，。；;：:、\s-]', '', s)
    return s


def norm_article(s):
    s = clean(s)
    if not s:
        return ''
    trans = str.maketrans('０１２３４５６７８９', '0123456789')
    s = s.translate(trans)
    m = re.fullmatch(r'第([0-9]{1,3})([条章节款]?)', s)
    if not m:
        return s
    n = int(m.group(1))
    suffix = m.group(2) or ''
    digits = '零一二三四五六七八九'
    if n < 10:
        cn = digits[n]
    elif n < 20:
        cn = '十' + (digits[n % 10] if n % 10 else '')
    elif n < 100:
        cn = digits[n // 10] + '十' + (digits[n % 10] if n % 10 else '')
    else:
        cn = str(n)
    return '第' + cn + suffix


def ngrams(s, n=3):
    s = canon(s)
    if not s:
        return set()
    if len(s) <= n:
        return {s}
    return {s[i:i+n] for i in range(len(s)-n+1)}


def jaccard(a, b):
    if not a or not b:
        return 0.0
    inter = len(a & b)
    return inter / (len(a) + len(b) - inter) if (len(a) or len(b)) else 0.0


def load_clauses():
    rows = []
    p = ROOT / 'dataset_paperC' / 'cn_statutes.json'
    if p.exists():
        for r in json.loads(p.read_text(encoding='utf-8')):
            rows.append({'law': clean(r.get('law')), 'no': clean(r.get('no')), 'text': clean(r.get('text')), 'origin': 'cn_statutes'})
    p2 = ROOT / 'dataset_paperA' / 'public_law_clauses.xlsx'
    if p2.exists():
        df = pd.read_excel(p2)
        for _, r in df.iterrows():
            rows.append({'law': clean(r.get('来源法规')), 'no': clean(r.get('条号')), 'text': clean(r.get('条款原文')), 'origin': 'paperA_public'})
    for sp, origin in [(ROOT / 'dataset_sci1' / 'sources_public', 'sci1_public_pilot'),
                       (ROOT / 'dataset_sci1' / 'sources_owner', 'sci1_owner_provided')]:
        if not sp.exists():
            continue
        for fp in sorted(sp.glob('*.json')):
            if fp.name == 'manifest.json':
                continue
            obj = json.loads(fp.read_text(encoding='utf-8'))
            law = clean(obj.get('source_doc') or obj.get('title') or fp.stem)
            for c in obj.get('clauses', []):
                rows.append({'law': law, 'no': clean(c.get('no')), 'text': clean(c.get('text')), 'origin': origin})
    clauses = pd.DataFrame(rows).drop_duplicates(subset=['law', 'no', 'text']).reset_index(drop=True)
    clauses['law_canon'] = clauses['law'].map(canon)
    clauses['no_norm'] = clauses['no'].map(norm_article)
    clauses['text_ng'] = clauses['text'].map(ngrams)
    return clauses


def match_law(source_doc, clauses):
    sd = canon(source_doc)
    if not sd:
        return None
    laws = clauses[['law', 'law_canon']].drop_duplicates()
    exact = laws[laws['law_canon'] == sd]
    if len(exact):
        return exact.iloc[0]['law']
    cand = laws[laws['law_canon'].map(lambda x: sd in x or x in sd)]
    if len(cand):
        cand = cand.assign(score=cand['law_canon'].map(lambda x: SequenceMatcher(None, sd, x).ratio()))
        return cand.sort_values('score', ascending=False).iloc[0]['law']
    return None


def validate_row(row, clauses_by_law):
    ev = clean(row.get('evidence_quote'))
    if row.get('source_type') != 'regulatory_indicator_library':
        return {'evidence_status': 'not_regulatory', 'matched_law': '', 'matched_no': '', 'evidence_sim': 0.0, 'best_clause_text': ''}
    if not ev:
        return {'evidence_status': 'no_evidence', 'matched_law': '', 'matched_no': '', 'evidence_sim': 0.0, 'best_clause_text': ''}
    law = match_law(row.get('source_doc'), clauses_by_law['all'])
    if law is None:
        return {'evidence_status': 'source_not_available', 'matched_law': '', 'matched_no': '', 'evidence_sim': 0.0, 'best_clause_text': ''}
    sub = clauses_by_law['by_law'].get(law)
    if sub is None or sub.empty:
        return {'evidence_status': 'source_not_available', 'matched_law': law, 'matched_no': '', 'evidence_sim': 0.0, 'best_clause_text': ''}
    art = norm_article(row.get('article_ref'))
    if art:
        hit = sub[sub['no_norm'] == art]
        if len(hit) and ev in hit.iloc[0]['text']:
            return {'evidence_status': 'substring_exact_article', 'matched_law': law, 'matched_no': hit.iloc[0]['no'], 'evidence_sim': 1.0, 'best_clause_text': hit.iloc[0]['text']}
    exact = sub[sub['text'].str.contains(re.escape(ev), regex=True, na=False)]
    if len(exact):
        r = exact.iloc[0]
        return {'evidence_status': 'substring_exact_law', 'matched_law': law, 'matched_no': r['no'], 'evidence_sim': 1.0, 'best_clause_text': r['text']}
    ev_ng = ngrams(ev)
    best = None
    best_score = 0.0
    for _, r in sub.iterrows():
        score = jaccard(ev_ng, r['text_ng'])
        if score > best_score:
            best_score = score
            best = r
    if best is not None and best_score >= 0.60:
        status = 'paraphrase_high'
    elif best is not None and best_score >= 0.40:
        status = 'paraphrase_mid'
    else:
        status = 'not_found_in_available_source'
    return {'evidence_status': status, 'matched_law': law, 'matched_no': best['no'] if best is not None else '', 'evidence_sim': round(best_score, 4), 'best_clause_text': best['text'] if best is not None else ''}


def sim(a, b):
    a = clean(a)
    b = clean(b)
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def compatible_formula(a, b):
    fa = clean(a.get('formula_text'))
    fb = clean(b.get('formula_text'))
    if not fa or not fb:
        return True
    da = canon(a.get('denominator'))
    db = canon(b.get('denominator'))
    if da and db and da != db:
        return False
    ua = clean(a.get('unit'))
    ub = clean(b.get('unit'))
    if ua and ub and ua != ub:
        return False
    return True


def cluster_regulatory(reg):
    reg = reg.reset_index(drop=True).copy()
    reg['block_law'] = reg.apply(lambda r: clean(r.get('matched_law')) or clean(r.get('source_doc')) or 'UNKNOWN', axis=1)
    reg['block_art'] = reg.apply(lambda r: clean(r.get('matched_no')) or norm_article(r.get('article_ref')) or '', axis=1)
    reg['block'] = reg.apply(lambda r: (r['block_law'] + '|' + r['block_art']) if r['block_art'] else (r['block_law'] + '|' + clean(r.get('business_domain'))), axis=1)
    parent = list(range(len(reg)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for _, idxs in reg.groupby('block').groups.items():
        idxs = list(idxs)
        for i in range(len(idxs)):
            for j in range(i + 1, len(idxs)):
                a = reg.loc[idxs[i]]
                b = reg.loc[idxs[j]]
                if clean(a.get('pmee')) != clean(b.get('pmee')):
                    continue
                if not compatible_formula(a, b):
                    continue
                name_s = sim(a.get('indicator_name'), b.get('indicator_name'))
                ev_s = sim(a.get('evidence_quote'), b.get('evidence_quote'))
                same_article = bool(clean(a.get('matched_no')) and clean(a.get('matched_no')) == clean(b.get('matched_no')))
                same_ev = bool(clean(a.get('evidence_quote')) and clean(a.get('evidence_quote')) == clean(b.get('evidence_quote')))
                same_formula = bool(clean(a.get('formula_text')) and clean(a.get('formula_text')) == clean(b.get('formula_text')))
                if (same_article and name_s >= 0.80) or (same_ev and name_s >= 0.70) or (same_formula and name_s >= 0.65) or (name_s >= 0.92 and ev_s >= 0.60):
                    union(idxs[i], idxs[j])
    clusters = defaultdict(list)
    for i in range(len(reg)):
        clusters[find(i)].append(i)
    rows = []
    for cid, (_, members) in enumerate(sorted(clusters.items(), key=lambda kv: (-len(kv[1]), kv[0])), 1):
        libs = sorted(set(reg.loc[m, 'source_lib'] for m in members))
        rows.append({
            'cluster_id': f'CL-{cid:05d}',
            'cluster_size': len(members),
            'libs': ''.join(libs),
            'n_libs': len(libs),
            'pmee': reg.loc[members[0], 'pmee'],
            'block_law': reg.loc[members[0], 'block_law'],
            'representative_name': reg.loc[members[0], 'indicator_name'],
            'member_row_ids': ';'.join(reg.loc[m, 'row_id'] for m in members),
        })
    cl = pd.DataFrame(rows)
    reg = reg.merge(cl[['cluster_id', 'member_row_ids']], left_on='row_id', right_on='member_row_ids', how='left')
    # 上面的 merge 对多成员簇不适用；改用 row_id -> cluster_id 映射
    mapping = {}
    for _, r in cl.iterrows():
        for rid in str(r['member_row_ids']).split(';'):
            if rid:
                mapping[rid] = r['cluster_id']
    reg['cluster_id'] = reg['row_id'].map(mapping)
    reg = reg.drop(columns=[c for c in ['member_row_ids'] if c in reg.columns])
    return reg, cl


def main():
    reg = pd.read_csv(OUT / 'register_clean.csv', encoding='utf-8-sig')
    clauses = load_clauses()
    clauses_by_law = {'all': clauses, 'by_law': {law: sub for law, sub in clauses.groupby('law')}}
    val_rows = []
    for _, row in reg.iterrows():
        v = validate_row(row, clauses_by_law)
        v['row_id'] = row['row_id']
        val_rows.append(v)
    val = pd.DataFrame(val_rows)
    reg2 = reg.merge(val, on='row_id', how='left')
    reg2.to_csv(OUT / 'evidence_validation.csv', index=False, encoding='utf-8-sig')

    reg_ab = reg2[reg2['source_type'] == 'regulatory_indicator_library'].copy()
    reg_cl, clusters = cluster_regulatory(reg_ab)
    reg_cl.to_csv(OUT / 'register_with_clusters.csv', index=False, encoding='utf-8-sig')
    clusters.to_csv(OUT / 'concept_cluster.csv', index=False, encoding='utf-8-sig')

    lines = []
    lines.append('# E1.2 证据校验与概念簇初检\n')
    lines.append('说明：本地可用法条源为 `dataset_paperC/cn_statutes.json`、`dataset_paperA/public_law_clauses.xlsx`、`dataset_sci1/sources_public` 公开法规与 `dataset_sci1/sources_owner` 自有源文档；未进入本地源的引用文件不做强行匹配，记为 `source_not_available`。\n')
    lines.append('## 证据校验状态\n')
    lines.append('| 库 | substring_exact_article | substring_exact_law | paraphrase_high | paraphrase_mid | not_found_in_available_source | source_not_available | no_evidence |')
    lines.append('|---|---:|---:|---:|---:|---:|---:|---:|')
    for lib in ['A', 'B', 'C']:
        sub = reg2[reg2['source_lib'] == lib]
        vc = sub['evidence_status'].value_counts().to_dict()
        lines.append('| %s | %d | %d | %d | %d | %d | %d | %d |' % (
            lib,
            vc.get('substring_exact_article', 0), vc.get('substring_exact_law', 0), vc.get('paraphrase_high', 0), vc.get('paraphrase_mid', 0), vc.get('not_found_in_available_source', 0), vc.get('source_not_available', 0), vc.get('no_evidence', 0),
        ))
    lines.append('\n## 概念簇，法规侧 A/B\n')
    lines.append('| 指标 | 数值 |')
    lines.append('|---|---:|')
    lines.append('| A/B 记录数 | %d |' % len(reg_ab))
    lines.append('| 概念簇数 | %d |' % len(clusters))
    lines.append('| 跨 A/B 簇 | %d |' % int((clusters['n_libs'] >= 2).sum()))
    lines.append('| A 独有簇 | %d |' % int((clusters['libs'] == 'A').sum()))
    lines.append('| B 独有簇 | %d |' % int((clusters['libs'] == 'B').sum()))
    lines.append('| 簇规模 > 5 | %d |' % int((clusters['cluster_size'] > 5).sum()))
    lines.append('\n## 捕获历史，仅 A/B 初步\n')
    cap = clusters['libs'].value_counts().to_dict()
    lines.append('| libs | 簇数 |')
    lines.append('|---|---:|')
    for libs, n in sorted(cap.items()):
        lines.append('| %s | %d |' % (libs, n))
    lines.append('\n## 下一步判断\n')
    lines.append('- 若 A/B 的 `substring_exact*` 比例低，不应急于做 capture-recapture；应先区分“原文字段是法条原文”还是“业务凝练转述”。')
    lines.append('- 指标库3保持为系统数据可得性层，不进入法规侧捕获。')
    lines.append('- 第三个法规侧捕获是否使用 Paper C 门控输出，应在证据校验后决定：若 A/B 多为凝练转述，则 E_rule 的原文跨度可作为校准层，而不是简单第三个样本。')
    (OUT / 'e1_evidence_cluster_summary.md').write_text('\n'.join(lines), encoding='utf-8')
    print(OUT / 'evidence_validation.csv')
    print(OUT / 'concept_cluster.csv')
    print(OUT / 'e1_evidence_cluster_summary.md')
    print(reg2['evidence_status'].value_counts().to_string())
    print(clusters['libs'].value_counts().to_string())


if __name__ == '__main__':
    main()

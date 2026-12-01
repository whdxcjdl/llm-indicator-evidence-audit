# -*- coding: utf-8 -*-
"""De-identified public release table for the 458 source-available records
(Comment 6). Reuses the ORIGINAL scoring pipeline (sci1_evidence_cluster +
sci1_evidence_validate_v2) so the released integer sufficient statistics
reproduce the paper's similarity scores EXACTLY:
    cov_best  = ngram_intersection / ngram_evidence
    jac_best  = ngram_intersection / (ngram_evidence + ngram_provision - ngram_intersection)
    lcs_ratio = lcs_chars / n_evidence_norm
    union_cov = ngram_intersection_union / ngram_evidence
Confidential columns (indicator text, formulas, system fields, enterprise info)
are dropped. A private rid->row_id map is written locally and NOT released."""
import sys, os, numpy as np, pandas as pd
TOOLS = r'F:\水利安全监管项目\小论文\_tools'
sys.path.insert(0, TOOLS)
from sci1_evidence_cluster import clean, ngrams, jaccard, load_clauses, match_law, norm_article  # noqa
from sci1_evidence_validate_v2 import norm_text, containment, lcs_ratio, tier  # noqa

SRC = r'F:\水利安全监管项目\小论文\dataset_sci1'
OUT = r'F:\水利安全监管项目\小论文\改写版\Apply Science\投稿材料\复现材料_按审稿意见\C06_可复现性\repo\data_public'
PRIV = r'F:\水利安全监管项目\小论文\改写版\Apply Science\投稿材料\复现材料_按审稿意见\C06_可复现性\_private_do_not_release'
os.makedirs(OUT, exist_ok=True); os.makedirs(PRIV, exist_ok=True)

# the authoritative 458 with stored tier/scores/flags/cluster
meta = pd.read_csv(os.path.join(SRC, 'register_with_clusters_v2_S2_source_available.csv'))
stored = pd.read_csv(os.path.join(SRC, 'evidence_validation_with_tier_v2.csv'))
stored = stored.set_index('row_id')
assert len(meta) == 458

clauses = load_clauses()
clauses['text_norm'] = clauses['text'].map(norm_text)
by_law = {k: g.reset_index(drop=True) for k, g in clauses.groupby('law')}
law_union = {k: (set().union(*g['text_ng']) if len(g) else set()) for k, g in clauses.groupby('law')}
laws_tbl = clauses[['law', 'law_canon']].drop_duplicates()

recs = []
for _, r in meta.iterrows():
    ev = clean(r['evidence_quote'])
    ev_n = norm_text(ev); ev_ng = ngrams(ev)
    law = match_law(r['source_doc'], laws_tbl)
    sub = by_law.get(law)
    best = {'cov': -1.0, 'lcs': 0.0, 'no': '', 'verbatim': False, 'ng': set()}
    for _, c in sub.iterrows():
        cov = containment(ev_ng, c['text_ng'])
        if cov <= best['cov'] - 0.15:
            continue
        lcs = lcs_ratio(ev_n, c['text_norm'])
        verb = bool(ev_n) and ev_n in c['text_norm']
        score = (1.0 if verb else 0.0, cov + lcs)
        cur = (1.0 if best['verbatim'] else 0.0, best['cov'] + best['lcs'])
        if score > cur:
            best = {'cov': cov, 'lcs': lcs, 'no': c['no'], 'verbatim': verb, 'ng': c['text_ng']}
    inter = len(ev_ng & best['ng'])
    inter_u = len(ev_ng & law_union.get(law, set()))
    recs.append({'row_id': r['row_id'], 'source_lib': r['source_lib'],
                 'source_doc': r['source_doc'], 'matched_article': best['no'],
                 'evidence_tier_v2': r['evidence_tier_v2'],
                 'cov_best': r['cov_best'], 'lcs_ratio': r['lcs_ratio'],
                 'jac_best': r['jac_best'], 'union_cov': r['union_cov'],
                 'verbatim': int(best['verbatim']),
                 'ngram_evidence': len(ev_ng), 'ngram_provision': len(best['ng']),
                 'ngram_intersection': inter, 'ngram_intersection_union': inter_u,
                 'n_evidence_norm': len(ev_n), 'lcs_chars': int(round(best['lcs'] * len(ev_n))),
                 'article_alignment': r['article_alignment'],
                 'version_drift_flag': r['version_drift_flag'], 'cluster_id': r['cluster_id']})

rel = pd.DataFrame(recs)

# verify integer stats reproduce stored scores
rel['cov_r'] = (rel['ngram_intersection'] / rel['ngram_evidence']).round(4)
rel['jac_r'] = (rel['ngram_intersection'] /
                (rel['ngram_evidence'] + rel['ngram_provision'] - rel['ngram_intersection'])).round(4)
rel['ucov_r'] = (rel['ngram_intersection_union'] / rel['ngram_evidence']).round(4)
for a, b in [('cov_best', 'cov_r'), ('jac_best', 'jac_r'), ('union_cov', 'ucov_r')]:
    d = (rel[a] - rel[b]).abs()
    print(f'{a}: max|diff|={d.max():.4f}  exact(<=1e-4): {(d<=1e-4).mean()*100:.1f}%')
# lcs chars reproduce lcs_ratio
rel['lcs_r'] = (rel['lcs_chars'] / rel['n_evidence_norm']).round(4)
d = (rel['lcs_ratio'] - rel['lcs_r']).abs()
print(f'lcs_ratio: max|diff|={d.max():.4f}  within 1e-3: {(d<=1e-3).mean()*100:.1f}%')
rel = rel.drop(columns=['cov_r', 'jac_r', 'ucov_r', 'lcs_r'])

# random ids
rng = np.random.default_rng(606)
order = rng.permutation(len(rel))
rid = {rel.iloc[i]['row_id']: f'R{j + 1:04d}' for j, i in enumerate(order)}
rel.insert(0, 'rid', rel['row_id'].map(rid))
pd.DataFrame({'rid': list(rid.values()), 'row_id': list(rid.keys())}).to_csv(
    os.path.join(PRIV, 'id_map_PRIVATE.csv'), index=False, encoding='utf-8-sig')
rel.drop(columns=['row_id']).to_csv(os.path.join(OUT, 'released_458_scored.csv'),
                                    index=False, encoding='utf-8-sig')
print('\nreleased', len(rel), '-> released_458_scored.csv ; tier:', rel['evidence_tier_v2'].value_counts().to_dict())

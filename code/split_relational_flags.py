# -*- coding: utf-8 -*-
"""Split the relational-constraint flags by constraint type and reconcile with the 47 shared clusters
(editor comment 3; Reviewer 1 point 5; Reviewer 2 points 4 and 5)."""
import sys, glob, os
import pandas as pd
sys.stdout.reconfigure(encoding='utf8')
BASE = r'F:\水利安全监管项目\小论文\dataset_sci1'
v = pd.read_csv(BASE + r'\kg_constraint_violations.csv')

def recs(df):
    out = set()
    for s in df.row_ids:
        out |= set(str(s).split('|'))
    return out

local = recs(v[v.type == '局部'])
R3 = recs(v[v.constraint == 'R3'])            # dimension conflict
R5 = recs(v[v.constraint == 'R5'])            # cross-library duplicate
rel = R3 | R5
print('R3 pairs', (v.constraint == 'R3').sum(), 'records', len(R3))
print('R5 pairs', (v.constraint == 'R5').sum(), 'records', len(R5))
print('relational records (134?):', len(rel))
print('R3 & R5 record overlap:', len(R3 & R5))
only95 = rel - local
print('relational-only (95?):', len(only95))
print('  of the 95: R3-only', len((only95 & R3) - R5), 'R5-only', len((only95 & R5) - R3),
      'both', len(only95 & R3 & R5))
print('  of all 134: R3', len(rel & R3), 'R5', len(rel & R5))

# shared clusters in the source-available scenario (Table 5: 47 shared of 339)
cand = glob.glob(BASE + r'\register_with_clusters_v2_S2*csv')
print('cluster file:', [os.path.basename(c) for c in cand])
rc = pd.read_csv(cand[0])
print('cols', [c for c in rc.columns if 'clus' in c.lower() or c in ('row_id', 'source_lib')][:8])
cidcol = [c for c in rc.columns if 'cluster' in c.lower()][0]
g = rc.groupby(cidcol).source_lib.nunique()
shared_clusters = set(g[g >= 2].index)
print('shared clusters:', len(shared_clusters))
rc_shared = set(rc[rc[cidcol].isin(shared_clusters)].row_id)
print('records in shared clusters:', len(rc_shared))
print('R5 duplicate records inside a shared cluster:', len(R5 & rc_shared), 'of', len(R5))
print('95 relational-only inside a shared cluster:', len(only95 & rc_shared))

# save the pair list for a reader confirmation sheet
rel_pairs = v[v.type == '关系'][['constraint', 'row_ids', 'detail', 'context']].copy()
rel_pairs.to_csv(r'F:\水利安全监管项目\小论文\改写版\Apply Science\投稿材料\审核脚本\relational_pairs.csv',
                 index=False, encoding='utf-8-sig')
print('saved relational_pairs.csv', len(rel_pairs))

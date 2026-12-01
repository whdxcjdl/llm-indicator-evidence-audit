# -*- coding: utf-8 -*-
"""
Comment 5: leave-one-regulation-out (LORO) validation.

Two folds of the same idea, holding out each of the 13 cited regulations in turn:

(A) Headline stability. Recompute the containment locatable share (tier E1-E3,
    i.e. cov_best >= 0.70) on the records of the other 12 regulations. If the
    75.1% barely moves when any single file is removed, the finding is not
    driven by one regulation (in particular not by the dam regulation, the only
    hydropower-specific file).

(B) Threshold transfer. The one decision boundary that is fitted on the corpus
    is the Youden-optimal Jaccard threshold. Refit it on the 12 training files
    (positive = containment-locatable) and apply it to the held-out regulation.
    Report the per-fold threshold and the balanced accuracy on the held-out
    file. A stable threshold that still classifies an unseen regulation shows
    the locatability rule transfers across regulations.
"""
import pandas as pd, numpy as np, os
SRC = r'F:\水利安全监管项目\小论文\dataset_sci1'
df = pd.read_csv(os.path.join(SRC, 'evidence_validation_with_tier_v2.csv'))
sa = df[df['evidence_tier_v2'].str.startswith(('E1', 'E2', 'E3', 'E4', 'E5', 'E6'))].copy()
sa['loc'] = sa['evidence_tier_v2'].str.startswith(('E1', 'E2', 'E3'))
sa['cov'] = sa['cov_best'].astype(float)
sa['jac'] = sa['jac_best'].astype(float)
files = sorted(sa['source_doc'].unique())
N, LOC = len(sa), int(sa['loc'].sum())
print(f'corpus: {N} records, {LOC} locatable, {100*LOC/N:.1f}%, {len(files)} files\n')


def youden_threshold(pos_scores, neg_scores):
    """threshold on score; predict positive if score>=t; maximize TPR-FPR."""
    cand = np.unique(np.concatenate([pos_scores, neg_scores]))
    cand = np.concatenate([[cand.min() - 1e-6], (cand[:-1] + cand[1:]) / 2, [cand.max() + 1e-6]])
    best_t, best_j = cand[0], -1
    for t in cand:
        tpr = (pos_scores >= t).mean() if len(pos_scores) else 0
        fpr = (neg_scores >= t).mean() if len(neg_scores) else 0
        j = tpr - fpr
        if j > best_j:
            best_j, best_t = j, t
    return best_t


print('(A) containment locatable share, each regulation held out')
print(f"{'held-out file':<42}{'n':>5}{'share of other 12':>20}")
sharesA = []
for f in files:
    rest = sa[sa['source_doc'] != f]
    s = 100 * rest['loc'].mean()
    sharesA.append(s)
    print(f'{f[:40]:<42}{int((sa["source_doc"]==f).sum()):>5}{s:>18.1f}%')
print(f"\nfull corpus 75.1%  |  LORO range {min(sharesA):.1f}% - {max(sharesA):.1f}%  "
      f"(spread {max(sharesA)-min(sharesA):.1f} pts)\n")

print('(B) refit Youden Jaccard threshold on 12 files, test on the held-out one')
print(f"{'held-out file':<42}{'thr':>8}{'bal.acc':>9}{'agree':>8}")
thrs, baccs, agrees = [], [], []
for f in files:
    tr = sa[sa['source_doc'] != f]
    te = sa[sa['source_doc'] == f]
    pos = tr.loc[tr['loc'], 'jac'].values
    neg = tr.loc[~tr['loc'], 'jac'].values
    t = youden_threshold(pos, neg)
    pred = te['jac'].values >= t
    y = te['loc'].values
    # balanced accuracy on held-out file
    tpr = pred[y].mean() if y.any() else np.nan
    tnr = (~pred[~y]).mean() if (~y).any() else np.nan
    bacc = np.nanmean([tpr, tnr])
    agree = (pred == y).mean()
    thrs.append(t); baccs.append(bacc); agrees.append(agree)
    print(f'{f[:40]:<42}{t:>8.3f}{bacc:>9.2f}{agree:>8.2f}')
thrs = np.array(thrs)
print(f"\nthreshold: median {np.median(thrs):.3f}, range {thrs.min():.3f}-{thrs.max():.3f}  "
      f"(full-corpus Youden 0.078)")
print(f"balanced accuracy on held-out file: mean {np.nanmean(baccs):.2f}, "
      f"min {np.nanmin(baccs):.2f}")
print(f"label agreement with containment on held-out file: mean {np.mean(agrees):.2f}")

out = pd.DataFrame({'held_out_file': files,
                    'n_records': [int((sa['source_doc'] == f).sum()) for f in files],
                    'locatable_share_other12_pct': np.round(sharesA, 2),
                    'refit_jaccard_threshold': np.round(thrs, 4),
                    'held_out_balanced_accuracy': np.round(baccs, 3),
                    'held_out_agreement': np.round(agrees, 3)})
out.to_csv(os.path.join(os.path.dirname(__file__), 'loro_validation_13.csv'),
           index=False, encoding='utf-8-sig')
print('\nsaved loro_validation_13.csv')

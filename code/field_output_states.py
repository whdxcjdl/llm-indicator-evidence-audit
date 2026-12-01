# -*- coding: utf-8 -*-
"""
Comment 4: instantiate the output policy (Eqs 5-8) on the 344 string-locatable
core records. For each record and each g-changing field we compute the state:
  abstain  = no supporting span for the field in the cited provision (mask m=1)
  partial  = the span exists but leaves several legal values (mask m=0, width w>0)
  emit     = the span fixes a single legal value               (mask m=0, width w=0)

Fields that change the indicator value g (paper Sec. 2, para. 14):
  responsible party, statistical period, threshold, denominator population.

Rules are lexical over the cited provision text (evidence_quote) plus, for
denominator, the extractor output. Every marker list is printed so the coding
is reproducible. A stratified sample is exported for human spot-check.
"""
import re, pandas as pd, os

SRC = r'F:\水利安全监管项目\dataset_sci1'  # placeholder, fixed below
SRC = r'F:\水利安全监管项目\小论文\dataset_sci1'
df = pd.read_csv(os.path.join(SRC, 'evidence_validation_with_tier_v2.csv'))
core = df[df['evidence_tier_v2'].str.startswith(('E1', 'E2', 'E3'))].copy()
assert len(core) == 344, len(core)

def nz(x):
    s = '' if pd.isna(x) else str(x).strip()
    return s

# ---- marker vocabularies (printed for the record) ----
SUBJ = ['生产经营单位','电力企业','电力建设','发电企业','供电企业','电网企业','用人单位',
        '运营单位','建设单位','施工单位','监理单位','设计单位','企业','公司','单位',
        '从业人员','作业人员','相关人员','责任部门','主要负责人','安全生产管理人员',
        '核设施营运单位','营运单位']
SUBJ_VAGUE = ['有关单位','有关部门','相关单位','相关部门','各单位','各部门','相关方']

PERIOD_EXACT = [r'每日',r'每天',r'每周',r'每月',r'每季',r'每半年',r'每年',r'逐日',r'逐月',
                r'实时',r'年度',r'\d+\s*(日|天|周|月|季|年|小时|分钟)(一次|内)?',r'一年一次',r'每\s*\d']
PERIOD_VAGUE = ['定期','及时','适时','随时','不定期','根据需要','按照.*标准','按.*技术标准',
                '按.*规定','按.*要求','按照.*规定','依据.*标准','相关技术标准','有关规定']

THRESH_NUM = [r'\d+\s*%',r'百分之',r'不少于\s*\d',r'不低于\s*\d',r'不得少于\s*\d',r'不得低于\s*\d',
              r'不超过\s*\d',r'不得超过\s*\d',r'不得多于\s*\d',r'≥',r'≤',r'至少\s*\d',r'达到\s*\d',
              r'\d+\s*(人|名|个|处|项|台|套|次)']
THRESH_QUAL = ['达标','合格','符合要求','符合.*要求','符合.*规定','有效','齐全','完善','落实到位',
               '到位','完整','规范','正常']
MODAL = ['应当','必须','应','须','不得','严禁','禁止','确保','保证']

# denominator "ought" population (not enumerated by text)
DENOM_OUGHT = ['应配','应落实','应测','应检','应建','应设','应达','应完成','应参','应培训',
               '应覆盖','应纳入','应整改','应报','应录','应持证','应签订','应开展','应']

def code_subject(ev):
    if any(v in ev for v in SUBJ_VAGUE) and not any(s in ev for s in SUBJ):
        return 'partial'
    if any(s in ev for s in SUBJ):
        return 'emit'
    return 'abstain'

def code_period(ev):
    if any(re.search(p, ev) for p in PERIOD_EXACT):
        return 'emit'
    if any(re.search(p, ev) for p in PERIOD_VAGUE):
        return 'partial'
    return 'abstain'

def code_threshold(ev):
    if any(re.search(p, ev) for p in THRESH_NUM):
        return 'emit'
    if any(re.search(p, ev) for p in THRESH_QUAL) or any(m in ev for m in MODAL):
        return 'partial'
    return 'abstain'

def code_denominator(row):
    den = nz(row['denominator'])
    if den == '':
        return 'abstain'           # no denominator field -> no span emitted
    # a denominator exists in the output; is the population fixed by the text?
    if any(den.startswith(o) or o in den for o in DENOM_OUGHT):
        return 'partial'           # "应配置数" etc.: the ought-population is not enumerated
    # does the provision itself state a concrete countable population?
    ev = nz(row['evidence_quote'])
    if any(re.search(p, ev) for p in THRESH_NUM):
        return 'emit'
    return 'partial'

rows = []
for _, r in core.iterrows():
    ev = nz(r['evidence_quote'])
    rows.append(dict(row_id=r['row_id'], source_lib=r['source_lib'],
                     tier=r['evidence_tier_v2'], pmee=r['pmee'],
                     name=nz(r['indicator_name']), ev=ev,
                     责任主体=code_subject(ev),
                     统计周期=code_period(ev),
                     阈值=code_threshold(ev),
                     分母总体=code_denominator(r)))
out = pd.DataFrame(rows)
FIELDS = ['责任主体', '统计周期', '阈值', '分母总体']

print('=== per-field output states on 344 core records ===')
hdr = f"{'field':<10}{'emit':>8}{'partial':>9}{'abstain':>9}"
print(hdr); print('-'*len(hdr))
for f in FIELDS:
    vc = out[f].value_counts()
    print(f"{f:<10}{vc.get('emit',0):>8}{vc.get('partial',0):>9}{vc.get('abstain',0):>9}")

# definite indicator = every g-changing field in emit state
out['definite'] = (out[FIELDS] == 'emit').all(axis=1)
print()
print('records with ALL four fields = emit (definite):', int(out['definite'].sum()), '/ 344')
print('by source_lib (definite):', out.groupby('source_lib')['definite'].sum().to_dict())

# at least one field partial/abstain
out['any_open'] = (out[FIELDS] != 'emit').any(axis=1)
print('records with >=1 open (partial/abstain) field:', int(out['any_open'].sum()), '/ 344')

out.to_csv(os.path.join(os.path.dirname(__file__), 'field_output_states_344.csv'),
           index=False, encoding='utf-8-sig')
print('\nsaved field_output_states_344.csv')

# samples per state for spot-check
print('\n=== samples (period) ===')
for st in ['emit', 'partial', 'abstain']:
    s = out[out['统计周期'] == st].head(2)
    for _, r in s.iterrows():
        print(f'  [{st}]', r['ev'][:70])
print('\n=== samples (denominator, lib B) ===')
b = out[out['source_lib'] == 'B']
for st in ['emit', 'partial']:
    s = b[b['分母总体'] == st].head(2)
    for _, r in s.iterrows():
        print(f'  [{st}]', r['name'][:40], '|', r['ev'][:50])

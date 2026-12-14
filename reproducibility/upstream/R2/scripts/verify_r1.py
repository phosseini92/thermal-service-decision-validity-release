from pathlib import Path
import pandas as pd
import numpy as np
import io
D=Path(__file__).resolve().parent.parent
m=pd.read_csv(D/'data/A40_matched_criterion_costs.csv')
x=m[m.dataset.isin(['phx','hou']) & m.false_feasible]
assert len(x)==54 and x.ref_selected.sum()==52
q=x[x.ref_selected].copy()
assert (q.policy_mean!=q.policy_ref).all()
assert (q.cost_gap_USD>1e-7).sum()==51
assert (q.cost_gap_USD.abs()<=1e-7).sum()==1
for k,expected in [('roof_kWp',(17,0,35)),('BESS_kW',(21,2,29)),('BESS_kWh',(47,3,2))]:
    v=q[k+'_ref']-q[k+'_mean']
    assert (int((v>1e-7).sum()),int((v<-1e-7).sum()),int((v.abs()<=1e-7).sum()))==expected
    q['delta_'+k]=v
p=q[q.threshold_C==35]
assert len(p)==23 and (p.delta_BESS_kWh>1e-7).sum()==22 and (p.delta_BESS_kWh.abs()<=1e-7).sum()==1
saved=pd.read_csv(D/'R1/correction_transitions.csv')
expected=pd.read_csv(io.StringIO(q.to_csv(index=False)))
pd.testing.assert_frame_equal(expected,saved,check_exact=False,rtol=1e-10,atol=1e-9)
print('PASS: 54 invalid; 52 feasible corrections; 52 policy changes; signed asset deltas; primary threshold; saved table matches.')

# Cross-check the paired representatives against the later independent reoptimization export.
r=pd.read_csv(D/'data/A41_reoptimized_decisions.csv')
b=r[(r.model=='base') & r.criterion.isin(['mean_event','warm_cycle'])]
keys=['city','events','roof_fraction','boundary','threshold_C']
paired=b[b.criterion.eq('mean_event')].merge(b[b.criterion.eq('warm_cycle')],on=keys,suffixes=('_mean','_ref'))
q['city']=q.dataset.map({'phx':'Phoenix','hou':'Houston'})
j=q.merge(paired,on=keys,suffixes=('_A40','_A41'))
assert len(j)==52
for k in ['policy','roof_kWp','BESS_kW','BESS_kWh','asset_cost_USD']:
    for crit in ['mean','ref']:
        a=j[f'{k}_{crit}_A40']; b=j[f'{k}_{crit}_A41']
        if k=='policy': assert a.eq(b).all()
        else: assert np.allclose(a,b,rtol=0,atol=1e-7)
print('PASS: 52 A40/A41 paired representative corrections agree.')

"""Independent checks of archived profiles, selected designs and derived results.
This does not rerun EnergyPlus, the optimizer or dispatch; it does not certify
unselected candidates, input authenticity, field validity or physical convergence.
"""
from pathlib import Path
import json
import pandas as pd
import numpy as np
R=Path(__file__).resolve().parents[1]
D=R/'evidence/R2/data'
def require(test,msg):
    if not bool(test): raise AssertionError(msg)
report={'scope':'archived profiles and selected-design arithmetic; not native simulation or optimization','cities':{}}
keys=['events','roof_fraction','boundary','threshold_C']
coeff=pd.read_csv(D/'A41_cost_scenarios.csv').set_index('model').loc['base']
all_bad=[]
for city,expected,expected_recovery,expected_duration in [('Phoenix',[9,15,8],9,44),('Houston',[14,8,0],17,43)]:
    p=pd.read_csv(D/f'A41_{city}_reference_profiles.csv')
    s=pd.read_csv(D/f'A41_{city}_ablation_decisions.csv')
    zones=['CORE_ZN']+[f'PERIMETER_ZN_{i}' for i in range(1,5)]
    require(len(p)==19656 and not p.duplicated(['event','weather','policy','step']).any(),city+' profile rows')
    require(np.isfinite(p[zones+['warm_C','mean_C','facility_kW','hvac_kW']]).all().all(),city+' finite data')
    require(len(s)==288 and not s.duplicated(keys+['criterion']).any(),city+' decision grid')
    error_warm=float((p.warm_C-p[zones].max(axis=1)).abs().max())
    require(error_warm<1e-10,city+' warmest zone')
    recovery=0
    for _,g in p.groupby(['event','weather','policy']):
        require(list(sorted(g.step))==list(range(468)),city+' time grid')
        recovery+=g.loc[g.step>=180,'warm_C'].max()>g.loc[g.step<180,'warm_C'].max()
    require(recovery==expected_recovery,city+' recovery peak count')
    q=s[s.status=='FEASIBLE_UNDER_CRITERION'].copy()
    require(len(q)==238 and q.max_EENS_kWh.eq(0).all(),city+' selected/EENS')
    errs=[]
    for r in q.itertuples():
        g=p[p.event.isin(r.events.split('+')) & (p.policy==r.policy)]
        require(len(g)==468*2*len(r.events.split('+')),city+' trajectory join')
        peak=float(g.warm_C.max())
        errs.append(abs(peak-r.reference_cycle_peak_C))
        require((peak<=r.threshold_C)==bool(r.reference_thermal_pass),city+' thermal classification')
        selected_window=g[g.step<180] if r.criterion.endswith('event') else g
        metric='warm_C' if r.criterion.startswith('warm') else 'mean_C'
        require(selected_window[metric].max()<=r.threshold_C+1e-8,city+' criterion eligibility')
    require(max(errs)<1e-9,city+' peak recomputation')
    cost=q.roof_kWp*coeff.pv_per_kWp+q.BESS_kW*coeff.battery_per_kW+q.BESS_kWh*coeff.battery_per_kWh
    error_cost=float((cost-q.asset_cost_USD).abs().max())
    require(error_cost<1e-6,city+' asset cost')
    m=q[q.criterion=='mean_event']; w=q[q.criterion=='warm_cycle']
    require(len(m)==60 and len(w)==59,city+' selections')
    bad=m[m.reference_thermal_pass.eq(False)].copy()
    counts=[int((bad.threshold_C==t).sum()) for t in (32,35,38)]
    require(counts==expected,city+' invalid counts')
    paired=bad.merge(w,on=keys,how='left',suffixes=('_mean','_ref'))
    paired['cost_gap']=paired.asset_cost_USD_ref-paired.asset_cost_USD_mean
    paired['city']=city
    all_bad.append(paired)
    long_duration=int((w.BESS_kWh/w.BESS_kW>8).sum());require(long_duration==expected_duration,city+' duration count')
    report['cities'][city]={'profiles':len(p),'trajectory_groups':p.groupby(['event','weather','policy']).ngroups,'selection_rows':len(s),'feasible_rows':len(q),'warmest_zone_error_C':error_warm,'selected_peak_error_C':max(errs),'cost_error_USD':error_cost,'mean_event_invalid_32_35_38':counts,'recovery_peak_later':int(recovery),'full_criterion_over_8h':long_duration,'median_correction_at_35_USD':float(paired.loc[paired.threshold_C==35,'cost_gap'].median())}
b=pd.concat(all_bad,ignore_index=True); paired=b.dropna(subset=['policy_ref']); positive=int((paired.cost_gap>1e-6).sum()); equal=int((paired.cost_gap.abs()<=1e-6).sum()); absent=int(b.policy_ref.isna().sum())
require((len(b),positive,equal,absent)==(54,51,1,2),'correction outcomes')
require((paired.policy_mean!=paired.policy_ref).all(),'policy changes')
require(int((paired.BESS_kWh_ref<paired.BESS_kWh_mean-1e-7).sum())==3,'reduced storage')
report['corrections']={'invalid':len(b),'positive':positive,'equal_cost':equal,'no_full_criterion_solution':absent,'policy_changes':len(paired),'reduced_battery_energy':3}
t=pd.read_csv(D/'A41_bidirectional_transfer.csv')
classification=np.where(t.max_EENS_kWh>1e-8,'ELECTRICAL_FAIL',np.where(t.min_thermal_margin_C<0,'THERMAL_FAIL','FEASIBLE'))
require((classification==t.transfer_status).all(),'transfer classification')
trans={c:{k:int(v) for k,v in g.transfer_status.value_counts().items()} for c,g in t.groupby('source')}
require(trans=={'Houston':{'THERMAL_FAIL':31,'ELECTRICAL_FAIL':22,'FEASIBLE':6},'Phoenix':{'ELECTRICAL_FAIL':50,'FEASIBLE':9}},'transfer totals')
report['transfer']=trans
report['status']='PASS'
print(json.dumps(report,indent=2))

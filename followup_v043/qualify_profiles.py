from pathlib import Path
import sys,zipfile,sqlite3,tempfile,itertools,math
import pandas as pd,numpy as np
ROOT=Path(__file__).resolve().parent;D=next(ROOT.glob('Paper6_v0.4.2A41*'));sys.path.insert(0,str(D))
from decision_core import dispatch
out=ROOT/'results'
# Frozen design readiness: 90%-SOC baseline full and mean solutions replayed at lower readiness.
a=pd.read_csv(D/'reoptimized_decisions.csv');a=a[(a.model=='base')&a.criterion.isin(['mean_event','warm_cycle'])&(a.status=='FEASIBLE_UNDER_CRITERION')];rows=[]
for city,g in a.groupby('city'):
 p=pd.read_csv(D/f'{city}_reference_profiles.csv');p={k:v.sort_values('step') for k,v in p.groupby(['event','weather','policy'])};s=pd.read_csv(D/f'{city}_solar_profiles.csv');s={k:v.sort_values('step')[list('ENSW')].to_numpy() for k,v in s.groupby(['event','weather'])}
 for r in g.itertuples():
  n=180 if r.boundary=='grid_restored' else 468; c=np.array([getattr(r,'roof_'+k+'_kWp') for k in 'ENSW'])
  for soc in [.9,.7,.5]:
   ens=max(dispatch(p[e,w,r.policy].facility_kW.to_numpy()[:n]-np.sum(s[e,w][:n]*c,axis=1),r.BESS_kW,r.BESS_kWh,s0=soc) for e,w in itertools.product(r.events.split('+'),'AB'))
   rows.append(dict(city=city,events=r.events,roof_fraction=r.roof_fraction,boundary=r.boundary,threshold_C=r.threshold_C,criterion=r.criterion,initial_SOC=soc,EENS_kWh=ens,electric_pass=ens<=1e-7,conditional_thermal_pass=bool(r.reference_thermal_pass),full_pass=ens<=1e-7 and bool(r.reference_thermal_pass)))
f=pd.DataFrame(rows);f.to_csv(out/'frozen_SOC_replay.csv',index=False);assert f[f.initial_SOC.eq(.9)].electric_pass.all();print(f[f.threshold_C.eq(35)].groupby(['city','criterion','initial_SOC']).agg(n=('city','size'),electric_pass=('electric_pass','sum'),full_pass=('full_pass','sum')).to_string())
# Exact conditional robust cost brackets for the nominal 90%-SOC policy library.
p=pd.read_csv(out/'policy_thresholds.csv');rr=[]
for k,g in p.groupby(['city','events','roof_fraction','boundary','initial_SOC']):
 g=g[g.min_electrical_cost_USD.notna()]; cuts=sorted(set(np.r_[g.warm_cycle-.5,g.warm_cycle,g.warm_cycle+.5]));
 for lo,hi in zip([-np.inf]+cuts,cuts+[np.inf]):
  t=lo if np.isfinite(lo) else hi-1
  possible=g[g.warm_cycle-.5<=t];certain=g[g.warm_cycle+.5<=t]
  rr.append(dict(zip(['city','events','roof_fraction','boundary','initial_SOC'],k),lower_C=lo,upper_C=hi,evaluation_C=t,possible_policy_count=len(possible),certain_policy_count=len(certain),optimistic_cost_USD=possible.min_electrical_cost_USD.min(),conservative_cost_USD=certain.min_electrical_cost_USD.min()))
pd.DataFrame(rr).to_csv(out/'conditional_robust_cost_regimes.csv',index=False)

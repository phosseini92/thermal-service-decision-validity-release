from pathlib import Path
import sys,itertools,math
import numpy as np,pandas as pd
ROOT=Path(__file__).resolve().parent; D=next(ROOT.glob('Paper6_v0.4.2A41*'));sys.path.insert(0,str(D))
s=(D/'run.py').read_text().split('rows=[]; audits=[];tie_transfer=[]')[0].replace('D=Path(__file__).resolve().parent','D=Path('+repr(str(D))+')');exec('\n'.join(l for l in s.splitlines() if not l.startswith('pd.DataFrame([dict(model=')))
OUT=ROOT/'results';OUT.mkdir(exist_ok=True)
old=pd.read_csv(D/'reoptimized_decisions.csv');old=old[old.model=='base'].set_index(['city','events','roof_fraction','boundary','threshold_C','criterion']); regs=[]; comps=[]; checks=[]; tiesout=[]; policies=[]
# R2 alternate energy sizing: direct forward SOC, integer binary search.
from numba import njit
@njit
def shortage(net,p,e,s0):
 s=s0*e; lost=0.
 for v in net:
  if v>=0:
   d=min(v,p,max(0.,s-.1*e)*.95*6);s-=d/(.95*6);lost+=(v-d)/6
   if lost>1e-7:return lost
  else:s+=min(-v,p,max(0.,.9*e-s)*6/.95)*.95/6
 return lost
@njit
def energy(net,P,s0):
 out=np.full(len(P),np.inf)
 for i in range(len(P)):
  if P[i]==0:
   if shortage(net[i],0.,0.,s0)<=1e-7:out[i]=0
   continue
  if shortage(net[i],P[i],400.,s0)>1e-7:continue
  lo=1;hi=400
  while lo<hi:
   mid=(lo+hi)//2
   if shortage(net[i],P[i],float(mid),s0)<=1e-7:hi=mid
   else:lo=mid+1
  out[i]=lo
 return out
for city,frac,bd in itertools.product(cities,[.1,.2,.6],['grid_restored','extended_island']):
 c,P,names=grid(frac);n=180 if bd=='grid_restored' else 468
 gen={k:np.sum(c[:,:,None]*v.T[None,:,:],axis=1)[:,:n] for k,v in sol[city].items()};nets={k:g.facility_kW.to_numpy()[None,:n]-gen[k[:2]] for k,g in prof[city].items()}
 for soc in [.9,.7,.5]:
  required={k:energy(v,P,soc) for k,v in nets.items()}
  for scope in scopes:
   ctx=dict(city=city,events=scope,roof_fraction=frac,boundary=bd,initial_SOC=soc);ss=list(itertools.product(scope.split('+'),'AB'))
   E=np.stack([np.maximum.reduce([required[e,w,pol] for e,w in ss]) for pol in pols]); T={m:np.array([max(prof[city][e,w,pol][f].iloc[:nt].max() for e,w in ss) for pol in pols]) for m,f,nt in [('mean_event','mean_C',180),('mean_cycle','mean_C',468),('warm_event','warm_C',180),('warm_cycle','warm_C',468)]}
   variants={'base':(coeff(),None)}
   if soc==.9:variants.update(duration_4h=(coeff(),4),duration_8h=(coeff(),8),OM_zero=(coeff(om=0),None),no_replacement=(coeff(repl=()),None),OM_2=(coeff(om=.02),None))
   for variant,(cc,cap) in variants.items():
    cost=c.sum(axis=1)[None,:]*cc[0]+P[None,:]*cc[1]+E*cc[2];el=E<=400
    if cap:el &= E<=cap*P[None,:]
    def choose(m,th):
     mask=el if m=='electric_only' else el&(T[m][:,None]<=th)
     if not mask.any():return None,[]
     best=cost[mask].min();ts=list(zip(*np.nonzero(mask&(np.abs(cost-best)<=1e-7))));return min(ts,key=lambda x:(pols[x[0]],*c[x[1]],P[x[1]],E[x])),ts
    def desc(z,ts,th):
     if z is None:return dict(status='NO_FEASIBLE_IN_GRID')
     j,i=z;return dict(status='FEASIBLE_UNDER_CRITERION',policy=pols[j],PV_kWp=c[i].sum(),BESS_kW=P[i],BESS_kWh=E[j,i],cost_USD=cost[j,i],margin_C=th-T['warm_cycle'][j],tie_count=len(ts),any_tied_valid=any(T['warm_cycle'][a]<=th for a,b in ts),all_tied_valid=all(T['warm_cycle'][a]<=th for a,b in ts))
    def pair(th):
     a,ta=choose('mean_event',th);b,tb=choose('warm_cycle',th);x=desc(a,ta,th);y=desc(b,tb,th);o={**{'mean_'+k:v for k,v in x.items()},**{'warm_'+k:v for k,v in y.items()}}
     o['regime']='NO_RELAXED_SOLUTION' if a is None else 'NO_FULL_SOLUTION' if b is None else 'REPRESENTATIVE_VALID' if x['margin_C']>=0 else 'EQUAL_COST_VALID_TIE' if x['any_tied_valid'] else 'ALL_RELAXED_OPTIMA_INVALID'
     if a is not None and b is not None:
      delta=y['cost_USD']-x['cost_USD'];assert delta>=-1e-7
      o.update(correction_USD=delta,correction_pct=100*delta/x['cost_USD'] if x['cost_USD'] else np.nan,delta_E_min=min(E[j,i] for j,i in tb)-max(E[j,i] for j,i in ta),delta_E_max=max(E[j,i] for j,i in tb)-min(E[j,i] for j,i in ta),pair_robust_0p5=x['margin_C']<-.5 and y['margin_C']>=.5)
     return o
    if variant=='base' and soc==.9:
     for j,p in enumerate(pols):policies.append(dict(**ctx,policy=p,**{k:v[j] for k,v in T.items()},min_electrical_cost_USD=cost[j,el[j]].min() if el[j].any() else np.nan))
     cuts=sorted(set(np.r_[T['mean_event'],T['warm_cycle']]))
     for lo,hi in zip([-np.inf]+cuts,cuts+[np.inf]):
      th=lo if np.isfinite(lo) else hi-1;regs.append(dict(**ctx,lower_C=lo,upper_C=hi,**pair(th)))
    for th in [32,35,38]:
     p=pair(th);comps.append(dict(**ctx,model=variant,threshold_C=th,**p))
     if variant=='base' and soc==.9:
      for m in ['electric_only','mean_event','mean_cycle','warm_event','warm_cycle']:
       z,t=choose(m,th);v=desc(z,t,th);o=old.loc[(city,scope,frac,bd,th,m)];passed=v['status']==o.status
       if z is not None:passed &= v['policy']==o.policy and v['tie_count']==o.tie_count and abs(v['cost_USD']-o.asset_cost_USD)<=1e-7 and v['BESS_kWh']==o.BESS_kWh and v['BESS_kW']==o.BESS_kW and abs(v['PV_kWp']-o.roof_kWp)<=1e-8
       checks.append(dict(**ctx,threshold_C=th,criterion=m,pass_regression=bool(passed)))
     for m in ['mean_event','warm_cycle']:
      z,t=choose(m,th)
      if z is not None:
       j,i=z;ens=max(dispatch(nets[e,w,pols[j]][i],P[i],float(E[j,i]),s0=soc) for e,w in ss);assert ens<=1e-7+1e-12,(ctx,variant,th,m,ens)
       if variant=='base' and soc==.9 and p.get('delta_E_min',0)<0:
        for j,i in t:tiesout.append(dict(**ctx,threshold_C=th,criterion=m,policy=pols[j],PV_kWp=c[i].sum(),BESS_kW=P[i],BESS_kWh=E[j,i],cost_USD=cost[j,i]))
for name,rows in [('exact_regimes',regs),('policy_thresholds',policies),('scenario_comparisons',comps),('baseline_regression',checks),('asset_ties',tiesout)]:pd.DataFrame(rows).to_csv(OUT/f'{name}.csv',index=False)
assert all(r['pass_regression'] for r in checks)
a=pd.DataFrame(comps);a['invalid']=a.mean_margin_C.lt(0);a['finite_correction']=a.invalid&a.warm_status.eq('FEASIBLE_UNDER_CRITERION');a['all_invalid']=a.regime.eq('ALL_RELAXED_OPTIMA_INVALID')
s=a.groupby(['city','initial_SOC','model','threshold_C']).agg(contexts=('city','size'),relaxed_feasible=('mean_cost_USD','count'),full_feasible=('warm_cost_USD','count'),nominal_invalid=('invalid','sum'),finite_correction=('finite_correction','sum'),all_ties_invalid_with_correction=('all_invalid','sum')).reset_index();s=s.merge(a[a.finite_correction].groupby(['city','initial_SOC','model','threshold_C']).agg(median_correction_USD=('correction_USD','median'),median_correction_pct=('correction_pct','median')).reset_index(),how='left');s.to_csv(OUT/'summary.csv',index=False)
print('rows',len(regs),len(comps),'regression',len(checks),'all pass');print(s[s.threshold_C.eq(35)].to_string(index=False));print(pd.DataFrame(tiesout).to_string(index=False))

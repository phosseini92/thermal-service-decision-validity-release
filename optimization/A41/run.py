
from pathlib import Path
import itertools, math, sys
import numpy as np,pandas as pd
from decision_core import dispatch,electrical_margins
D=Path(__file__).resolve().parent
cities=['Phoenix','Houston']; keys=list('ENSW')
pols=['control','cap4','cap6','cap8','adaptive4','adaptive6','adaptive8']
scopes=['H1','H2','H3','H1+H2+H3']
index=['events','roof_fraction','boundary','threshold_C']
prof={};sol={};orig={};areas={}
for city in cities:
 r=pd.read_csv(D/f'{city}_reference_profiles.csv')
 s=pd.read_csv(D/f'{city}_solar_profiles.csv')
 prof[city]={k:g.sort_values('step') for k,g in r.groupby(['event','weather','policy'])}
 sol[city]={k:g.sort_values('step')[keys].to_numpy() for k,g in s.groupby(['event','weather'])}
 assert len(prof[city])==42 and len(sol[city])==6 and all(np.array_equal(g.step,np.arange(468)) for g in prof[city].values())
 areas[city]=pd.read_csv(D/f'{city}_roof_geometry.csv').set_index('orientation').loc[keys,'net_m2'].to_numpy()
 orig[city]=pd.read_csv(D/f'{city}_ablation_decisions.csv')
assert np.allclose(areas[cities[0]],areas[cities[1]],rtol=0,atol=1e-10)
def coeff(rate=.05,om=.04,repl=(15,),es=1.,ps=1.,pv=1.):
 ann=sum((1+rate)**-t for t in range(1,31))
 mult=1+om*ann+sum((1+rate)**-t for t in repl)
 return np.array([(2344+25*ann)*pv,705*mult*ps,616*mult*es])
models={'base':coeff(),'energy_half':coeff(es=.5),'energy_1p5':coeff(es=1.5),'energy_double':coeff(es=2),
 'power_half':coeff(ps=.5),'power_1p5':coeff(ps=1.5),'pv_half':coeff(pv=.5),'pv_1p5':coeff(pv=1.5),
 'discount_3':coeff(rate=.03),'discount_7':coeff(rate=.07),'OM_2':coeff(om=.02),
 'replacement_10_20':coeff(repl=(10,20)),'replacement_20':coeff(repl=(20,)),
 'legacy_CAPEX':np.array([1000.,250.,300.]),'duration_8h':coeff()}
pd.DataFrame([dict(model=k,pv_per_kWp=v[0],battery_per_kW=v[1],battery_per_kWh=v[2],max_duration_h=8 if k=='duration_8h' else np.nan) for k,v in models.items()]).to_csv(D/'cost_scenarios.csv',index=False)
def grid(frac):
 seen=set();c=[];names=[]
 for name in ['none','ALL','S','EW']:
  a=areas['Phoenix']*frac*.2*np.array([name=='ALL' or k in name for k in keys]);mx=a.sum()
  for lv in ([0] if name=='none' else [2.5*i for i in range(1,math.ceil(mx/2.5))]+[mx]):
   v=np.zeros(4) if mx==0 else a*lv/mx;k=tuple(np.round(v,10))
   if k not in seen:seen.add(k);c.append(v);names.append(name)
 return np.repeat(c,13,axis=0),np.tile(np.arange(13)*2.5,len(names)),np.repeat(names,13)
def req(net,P):
 v=(np.maximum(net,0)/.95-.95*np.minimum(np.maximum(-net,0),P[:,None]))/6
 S=np.concatenate([np.zeros((len(P),1)),np.cumsum(v,axis=1)],axis=1)
 d=np.max(S-np.minimum.accumulate(S,axis=1),axis=1);a=S.max(axis=1);g=np.maximum(net.max(axis=1),0)-P
 E=np.ceil(np.maximum(d,a)/.8)
 E=np.where((P>0)&(E==0),1,E)
 E=np.where((g<=0)&((P!=0)|(E==0)),E,np.inf)
 # same near-boundary dispatch as archived algorithm
 for i in np.flatnonzero((g<=6.00001e-7)&(np.maximum(d,a)<=320.0000001053)):
  low=max(0 if P[i]==0 else 1,math.ceil((max(d[i],a[i])-1.053e-7)/.8))
  if low<=400 and ((P[i]==0)==(low==0)) and (low<E[i] or (g[i]>0 and not np.isfinite(E[i]))):
   if dispatch(net[i],P[i],float(low),s0=.9)<=1e-7:E[i]=low
 return E
rows=[]; audits=[];tie_transfer=[]
for city,frac,bd in itertools.product(cities,[.1,.2,.6],['grid_restored','extended_island']):
 c,P,names=grid(frac); n=180 if bd=='grid_restored' else 468
 gen={k:np.sum(c[:,:,None]*v.T[None,:,:],axis=1)[:,:n] for k,v in sol[city].items()}
 required={k:req(g.facility_kW.to_numpy()[None,:n]-gen[k[:2]],P) for k,g in prof[city].items()}
 for scope in scopes:
  ss=list(itertools.product(scope.split('+'),'AB'))
  E=np.stack([np.maximum.reduce([required[e,w,pol] for e,w in ss]) for pol in pols])
  T={m:np.array([max(prof[city][e,w,pol][f].iloc[:nT].max() for e,w in ss) for pol in pols]) for m,f,nT in [('mean_event','mean_C',180),('mean_cycle','mean_C',468),('warm_event','warm_C',180),('warm_cycle','warm_C',468)]}
  for th,model in itertools.product([32,35,38],models):
   cc=models[model]
   cost=c.sum(axis=1)[None,:]*cc[0]+P[None,:]*cc[1]+E*cc[2]
   el=(E<=400)
   if model=='duration_8h':el &= E<=8*P[None,:]
   for m in ['electric_only','mean_event','warm_event','mean_cycle','warm_cycle']:
    if model!='base' and m not in ['electric_only','mean_event','warm_cycle']:continue
    mask=el if m=='electric_only' else el&(T[m][:,None]<=th)
    row=dict(city=city,events=scope,roof_fraction=frac,boundary=bd,threshold_C=th,model=model,criterion=m,status='NO_FEASIBLE_IN_GRID')
    if mask.any():
     best=cost[mask].min()
     ties=list(zip(*np.nonzero(mask&(np.abs(cost-best)<=1e-7))))
     j,i=min(ties,key=lambda x:(pols[x[0]],*c[x[1]],P[x[1]],E[x]))
     ep=float(E[j,i]);po=float(P[i]);pol=pols[j]
     ens=max(dispatch(prof[city][e,w,pol].facility_kW.to_numpy()[:n]-gen[e,w][i],po,ep,s0=.9) for e,w in ss)
     assert ens<=1e-7+1e-12
     row.update(status='FEASIBLE_UNDER_CRITERION',policy=pol,roof_layout=names[i],roof_kWp=c[i].sum(),BESS_kW=po,BESS_kWh=ep,asset_cost_USD=cost[j,i],reference_cycle_peak_C=T['warm_cycle'][j],reference_thermal_pass=T['warm_cycle'][j]<=th,any_tied_reference_valid=any(T['warm_cycle'][jj]<=th for jj,ii in ties),tie_count=len(ties),max_EENS_kWh=ens,**{f'roof_{k}_kWp':c[i,kk] for kk,k in enumerate(keys)})

     if model=='base' and m=='warm_cycle':
      destination=cities[1-cities.index(city)]
      for jj,ii in ties:
       tp=pols[jj];tc=c[ii];tP=float(P[ii]);tE=float(E[jj,ii])
       te=max(dispatch(prof[destination][e,w,tp].facility_kW.to_numpy()[:n]-np.sum(sol[destination][e,w][:n]*tc[None,:],axis=1),tP,tE) for e,w in ss)
       tm=th-max(prof[destination][e,w,tp].warm_C.max() for e,w in ss)
       tie_transfer.append(dict(source=city,destination=destination,events=scope,roof_fraction=frac,boundary=bd,threshold_C=th,policy=tp,roof_layout=names[ii],roof_kWp=tc.sum(),BESS_kW=tP,BESS_kWh=tE,**{f'roof_{k}_kWp':tc[kk] for kk,k in enumerate(keys)},EENS_kWh=te,thermal_margin_C=tm,status='ELECTRICAL_FAIL' if te>1e-7 else 'THERMAL_FAIL' if tm<0 else 'FEASIBLE'))
    rows.append(row)
d=pd.DataFrame(rows);d.to_csv(D/'reoptimized_decisions.csv',index=False)
for city in cities:
 b=d[(d.city==city)&(d.model=='base')&(d.criterion!='electric_only')].merge(orig[city],on=index+['criterion'],suffixes=('_new','_old'),validate='one_to_one')
 assert len(b)==288 and (b.status_new==b.status_old).all()
 f=b[b.status_new=='FEASIBLE_UNDER_CRITERION']
 for fld in ['asset_cost_USD','BESS_kW','BESS_kWh','roof_kWp',*[f'roof_{k}_kWp' for k in keys]]:
  assert np.allclose(f[fld+'_new'],f[fld+'_old'],atol=1e-7,rtol=0),(city,fld)
 assert (f.policy_new==f.policy_old).all()
 assert (f.tie_count_new==f.tie_count_old).all()
 assert (f.any_tied_reference_valid_new==f.any_tied_reference_valid_old).all()
 audits.append(dict(city=city,rows=len(b),feasible=len(f),max_cost_difference=(f.asset_cost_USD_new-f.asset_cost_USD_old).abs().max(),max_tie_difference=(f.tie_count_new-f.tie_count_old).abs().max()))
pd.DataFrame(audits).to_csv(D/'baseline_regression.csv',index=False)
# replay exact frozen local full-criterion designs, directional and swapped load / solar diagnostic
def replay(load,solar,c,P,E):
 net=load-np.sum(solar*c[None,:],axis=1)
 g=electrical_margins(net,P,E)
 soc=.9*E;ens=0.;power=0.;energy=0.;min_soc=soc
 for x in net:
  ch=min(max(-x,0),P,max(0.,.9*E-soc)*6/.95)
  need=max(x,0);dis=min(need,P,max(0.,soc-.1*E)*.95*6)
  power+=max(0.,need-P)/6;energy+=(min(need,P)-dis)/6
  ens+=(need-dis)/6;soc+=(.95*ch-dis/.95)/6
  assert .1*E-1e-8<=soc<=.9*E+1e-8
  min_soc=min(min_soc,soc)
 assert abs(ens-dispatch(net,P,E))<=1e-8 and abs(ens-power-energy)<=1e-8
 return dict(EENS_kWh=ens,power_shortage_kWh=power,energy_shortage_kWh=energy,power_margin_kW=-g[0],window_margin_kWh=-g[1],prefix_margin_kWh=-g[2],min_SOC_fraction=min_soc/E if E else np.nan,load_kWh=load.sum()/6,PV_kWh=np.sum(solar*c[None,:])/6)
base=d[(d.model=='base')&(d.criterion=='warm_cycle')].copy()
tr=[];sw=[]
for _,r in base[base.status=='FEASIBLE_UNDER_CRITERION'].iterrows():
 city=r.city;dest=cities[1-cities.index(city)];n=180 if r.boundary=='grid_restored' else 468
 c=r[[f'roof_{k}_kWp' for k in keys]].to_numpy(float);P=r.BESS_kW;E=r.BESS_kWh
 ix={k:r[k] for k in index}
 target=base[(base.city==dest)&np.logical_and.reduce([base[k]==v for k,v in ix.items()])].iloc[0]
 ds=[]
 for e,w in itertools.product(r.events.split('+'),'AB'):
  for lc,sc in itertools.product([city,dest],repeat=2):
   g=prof[lc][e,w,r.policy];s=sol[sc][e,w][:n]
   q=replay(g.facility_kW.to_numpy()[:n],s,c,P,E)
   row=dict(source=city,destination=dest,**ix,event=e,weather=w,policy=r.policy,load_city=lc,solar_city=sc,**q,thermal_margin_C=r.threshold_C-g.warm_C.max())
   sw.append(row)
   if lc==sc==dest:ds.append(row)
   if lc==sc==city:assert q['EENS_kWh']<=1e-7 and row['thermal_margin_C']>=0
 en=max(q['EENS_kWh'] for q in ds);mt=min(q['thermal_margin_C'] for q in ds)
 status='ELECTRICAL_FAIL' if en>1e-7 else 'THERMAL_FAIL' if mt<0 else 'FEASIBLE'
 if status=='FEASIBLE':assert target.status=='FEASIBLE_UNDER_CRITERION' and r.asset_cost_USD>=target.asset_cost_USD-1e-7
 tr.append(dict(source=city,destination=dest,**ix,policy=r.policy,roof_kWp=r.roof_kWp,BESS_kW=P,BESS_kWh=E,source_cost=r.asset_cost_USD,destination_optimum=target.asset_cost_USD,transfer_status=status,max_EENS_kWh=en,min_thermal_margin_C=mt,min_power_margin_kW=min(q['power_margin_kW'] for q in ds),min_window_margin_kWh=min(q['window_margin_kWh'] for q in ds),min_prefix_margin_kWh=min(q['prefix_margin_kWh'] for q in ds),feasible_cost_gap=r.asset_cost_USD-target.asset_cost_USD if status=='FEASIBLE' else np.nan))
pd.DataFrame(tr).to_csv(D/'bidirectional_transfer.csv',index=False);pd.DataFrame(sw).to_csv(D/'scenario_swap_diagnostics.csv',index=False)
# compare price scenarios, no-feasible kept distinct
g=d.pivot(index=['city','model']+index,columns='criterion',values='asset_cost_USD').reset_index()
s=[]
for (city,model),a in d.groupby(['city','model']):
 x=a[a.criterion=='mean_event'];y=a[a.criterion=='warm_cycle'];el=a[a.criterion=='electric_only']
 m=x.merge(y,on=index,suffixes=('_mean','_warm'),validate='one_to_one')
 f=m[m.status_mean=='FEASIBLE_UNDER_CRITERION'];bad=f[f.reference_thermal_pass_mean==False]
 finite=bad[bad.status_warm=='FEASIBLE_UNDER_CRITERION']
 s.append(dict(city=city,model=model,electric_selected=int((el.status=='FEASIBLE_UNDER_CRITERION').sum()),electric_invalid=int((el.reference_thermal_pass==False).sum()),mean_selected=len(f),mean_invalid=len(bad),mean_invalid_all_ties=int((bad.any_tied_reference_valid_mean==False).sum()),warm_selected=int((y.status=='FEASIBLE_UNDER_CRITERION').sum()),invalid_without_reference=len(bad)-len(finite),median_correction_USD=(finite.asset_cost_USD_warm-finite.asset_cost_USD_mean).median(),median_correction_pct=((finite.asset_cost_USD_warm/finite.asset_cost_USD_mean-1)*100).median()))
pd.DataFrame(s).to_csv(D/'economic_summary.csv',index=False)
print('decisions',len(d),'transfer',len(tr),'swap',len(sw));print(pd.DataFrame(audits));print(pd.DataFrame(tr).groupby(['source','transfer_status']).size());print(pd.DataFrame(s).to_string(index=False))

# Local feasibility margins for all five baseline criteria (including electrical-only).
local=[]
for _,r in d[(d.model=='base')&(d.status=='FEASIBLE_UNDER_CRITERION')].iterrows():
 city=r.city;n=180 if r.boundary=='grid_restored' else 468
 c=r[[f'roof_{k}_kWp' for k in keys]].to_numpy(float)
 for e,w in itertools.product(r.events.split('+'),'AB'):
  g=prof[city][e,w,r.policy];q=replay(g.facility_kW.to_numpy()[:n],sol[city][e,w][:n],c,r.BESS_kW,r.BESS_kWh)
  assert q['EENS_kWh']<=1e-7+1e-12
  local.append(dict(city=city,**{k:r[k] for k in index},criterion=r.criterion,policy=r.policy,event=e,weather=w,thermal_margin_C=r.threshold_C-g.warm_C.max(),**q))
pd.DataFrame(local).to_csv(D/'local_constraint_margins.csv',index=False)
swf=pd.DataFrame(sw)
ix=['source','destination','events','roof_fraction','boundary','threshold_C','policy']
sg=swf.assign(load_replaced=swf.load_city==swf.destination,solar_replaced=swf.solar_city==swf.destination).groupby(ix+['load_replaced','solar_replaced'],as_index=False).agg(max_EENS_kWh=('EENS_kWh','max'),min_thermal_margin_C=('thermal_margin_C','min'),max_power_shortage_kWh=('power_shortage_kWh','max'),max_energy_shortage_kWh=('energy_shortage_kWh','max'))
rec=[]
for k,g in sg.groupby(ix):
 a={(bool(r.load_replaced),bool(r.solar_replaced)):r.max_EENS_kWh for r in g.itertuples()}
 dest=g[g.load_replaced&g.solar_replaced].iloc[0]
 rec.append(dict(zip(ix,k),source_EENS=a[False,False],load_only_EENS=a[True,False],solar_only_EENS=a[False,True],destination_EENS=a[True,True],both_fail=a[True,True]>1e-7,load_only_fail=a[True,False]>1e-7,solar_only_fail=a[False,True]>1e-7,dest_power_shortage=dest.max_power_shortage_kWh,dest_energy_shortage=dest.max_energy_shortage_kWh))
pd.DataFrame(rec).to_csv(D/'swap_by_design.csv',index=False)
print('local margin scenario replays',len(local))

pd.DataFrame(tie_transfer).to_csv(D/'tied_optimum_transfer.csv',index=False)
print('tied optimum transfer rows',len(tie_transfer))

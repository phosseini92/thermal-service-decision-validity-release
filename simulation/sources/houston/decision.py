"""Finite-grid policy eligibility and complete ties, exact original battery dispatch.
All results are conditional on prescribed profile supply, not a shortage-thermal simulation.
"""
from audit import *
from decision_core import dispatch
SCI=tuple(p for p in POL if p!='sham')
CRIT=('mean_event','warm_event','mean_cycle','warm_cycle')
def load_prior(minutes,policies=SCI):
    return {(w,p):npzload(D/'prior'/str(minutes)/f'H2_{w}_{p}.npz') for w in 'AB' for p in policies}
def solar(profiles,minutes,mode):
    f=10//minutes;manifest=read_csv(D/'run_manifest.csv');ret={}
    for w in 'AB':
        m=next(r for r in manifest if r['event']=='H2' and r['weather']==w and r['policy']=='control')
        x=profiles[w,'control']
        ret[w]=pv(x['irr'].reshape(N,f,4).mean(axis=1),D/m['epw'],10) if mode=='aligned' else pv(x['irr'],D/m['epw'],minutes)
    return ret
def view(x,minutes,mode):
    return aligned(x,minutes) if mode=='aligned' else x
def thermal(x,scale):
    return {f'{space}_{period}':float(x[space][A*scale:(B if period=='event' else C)*scale].max()) for space in ('mean','warm') for period in ('event','cycle')}
def layouts(frac):
    area={r['orientation']:float(r['net_m2']) for r in read_csv(D/'reference/roof_surfaces.csv')}
    areas=np.array([area[k] for k in 'ENSW']);result=[np.zeros(4)]
    for ids in ([0,1,2,3],[2],[0,3]):
        c=np.zeros(4);c[ids]=areas[ids]*.2*frac;total=c.sum()
        for v in list(np.arange(2.5,total,2.5))+[total]:
            x=c*(v/total)
            if not any(np.allclose(x,y,atol=1e-10,rtol=0) for y in result):result.append(x)
    return np.array(result)
def candidates(profiles,minutes,mode='aligned'):
    f=1 if mode=='aligned' else 10//minutes;dt=1/(6*f)
    sol=solar(profiles,minutes,mode);pols=sorted({p for w,p in profiles if p!='sham'})
    require(set(profiles)=={(w,p) for w in 'AB' for p in pols},'incomplete weather coverage')
    profiles={k:view(x,minutes,mode) for k,x in profiles.items()}
    cost=next(r for r in read_csv(D/'A41_cost_scenarios.csv') if r['model']=='base')
    P=np.arange(0,30.1,2.5);allrows=[]
    for frac in [.1,.2,.6]:
        Cpv=layouts(frac)
        for boundary,n in [('grid_restored',180),('extended_island',468)]:
            for pol in pols:
                good=np.ones((len(Cpv),len(P)),bool);need=np.zeros(good.shape);peaks=[]
                for w in 'AB':
                    x=profiles[w,pol];peaks.append(thermal(x,f))
                    l=x['facility'][A*f:(A+n)*f];g=sol[w][A*f:(A+n)*f]@Cpv.T
                    net=l[None,:]-g.T;pos=np.maximum(net,0)
                    good &= pos.max(axis=1)[:,None]<=P[None,:]+1e-10
                    s=(pos[:,None,:]/.95-.95*np.minimum(np.maximum(-net[:,None,:],0),P[None,:,None]))*dt
                    s=np.concatenate([np.zeros((*s.shape[:2],1)),np.cumsum(s,axis=-1)],axis=-1)
                    need=np.maximum(need,(s-np.minimum.accumulate(s,axis=-1)).max(axis=-1)/.8)
                E=np.ceil(need-1e-10).clip(min=0);E[(E==0)&(P[None,:]>0)]=1
                good &= (E<=400)&((E==0)==(P[None,:]==0))
                value=Cpv.sum(1)[:,None]*float(cost['pv_per_kWp'])+P[None,:]*float(cost['battery_per_kW'])+E*float(cost['battery_per_kWh'])
                value[~good]=np.inf
                for i,j in zip(*np.where(good)):
                    allrows.append(dict(physical_minutes=minutes,dispatch_grid=mode,roof_fraction=frac,boundary=boundary,policy=pol,asset_cost_USD=float(value[i,j]),BESS_kW=float(P[j]),BESS_kWh=float(E[i,j]),**{f'roof_{k}_kWp':float(v) for k,v in zip('ENSW',Cpv[i])},**{k:max(t[k] for t in peaks) for k in CRIT}))
    return allrows,profiles,sol,dt,f
def lex(r):
    return (r['policy'],*[r[f'roof_{k}_kWp'] for k in 'ENSW'],r['BESS_kW'],r['BESS_kWh'])
def verify_dispatch(r,profiles,sol,dt,f):
    p,e=r['BESS_kW'],r['BESS_kWh'];c=np.array([r[f'roof_{k}_kWp'] for k in 'ENSW']);n=180 if r['boundary']=='grid_restored' else 468
    return max(dispatch(profiles[w,r['policy']]['facility'][A*f:(A+n)*f]-sol[w][A*f:(A+n)*f]@c,p,e,dt=dt) for w in 'AB')
def selection(data,profiles,sol,dt,f,minutes,mode,scope):
    rows=[];ties=[]
    for frac in [.1,.2,.6]:
        for boundary in ('grid_restored','extended_island'):
            cc=[r for r in data if r['roof_fraction']==frac and r['boundary']==boundary]
            for th in [32,35,38]:
                for crit in CRIT:
                    eligible=[r for r in cc if r[crit]<=th]
                    base=dict(physical_minutes=minutes,dispatch_grid=mode,scope=scope,events='H2',roof_fraction=frac,boundary=boundary,threshold_C=th,criterion=crit)
                    if not eligible:
                        rows.append(dict(**base,status='NO_FEASIBLE_IN_GRID',tie_count=0,any_tied_reference_valid='',policy='',asset_cost_USD='',BESS_kW='',BESS_kWh='',**{f'roof_{k}_kWp':'' for k in 'ENSW'},reference_cycle_peak_C='',reference_thermal_pass='',max_EENS_kWh=''));continue
                    best=min(r['asset_cost_USD'] for r in eligible);tt=sorted([r for r in eligible if abs(r['asset_cost_USD']-best)<=1e-7],key=lex);r=tt[0]
                    for t in tt:
                        ee=verify_dispatch(t,profiles,sol,dt,f);require(ee<=1e-7,'exact selected dispatch failure')
                        ties.append(dict(**base,policy=t['policy'],asset_cost_USD=t['asset_cost_USD'],BESS_kW=t['BESS_kW'],BESS_kWh=t['BESS_kWh'],**{f'roof_{k}_kWp':t[f'roof_{k}_kWp'] for k in 'ENSW'},warm_cycle=t['warm_cycle'],reference_thermal_pass=t['warm_cycle']<=th,max_EENS_kWh=ee))
                    rows.append(dict(**base,status='FEASIBLE_UNDER_CRITERION',tie_count=len(tt),any_tied_reference_valid=any(t['warm_cycle']<=th for t in tt),policy=r['policy'],asset_cost_USD=r['asset_cost_USD'],BESS_kW=r['BESS_kW'],BESS_kWh=r['BESS_kWh'],**{f'roof_{k}_kWp':r[f'roof_{k}_kWp'] for k in 'ENSW'},reference_cycle_peak_C=r['warm_cycle'],reference_thermal_pass=r['warm_cycle']<=th,max_EENS_kWh=verify_dispatch(r,profiles,sol,dt,f)))
    return rows,ties
def verify_historical(rows):
    orig=[r for r in read_csv(D/'A41_Houston_ablation_decisions.csv') if r['events']=='H2']
    require(len(rows)==len(orig)==72,'historical grid count')
    for a in rows:
        b=next(r for r in orig if r['criterion']==a['criterion'] and r['boundary']==a['boundary'] and float(r['roof_fraction'])==a['roof_fraction'] and int(r['threshold_C'])==a['threshold_C'])
        require(a['status']==b['status'],'historical status mismatch')
        if a['status']=='NO_FEASIBLE_IN_GRID':continue
        require(a['policy']==b['policy'] and a['tie_count']==int(float(b['tie_count'])),'historical policy/tie mismatch '+str(a))
        for k in ['asset_cost_USD','BESS_kW','BESS_kWh','reference_cycle_peak_C',*[f'roof_{k}_kWp' for k in 'ENSW']]:
            require(abs(float(a[k])-float(b[k]))<=1e-6,'historical value mismatch '+k)
        require(str(a['reference_thermal_pass'])==b['reference_thermal_pass'] and str(a['any_tied_reference_valid'])==b['any_tied_reference_valid'],'historical feasibility/tie classification')
def corrections(rows):
    output=[]
    for a in rows:
        if a['criterion']!='mean_event':continue
        b=next(r for r in rows if r['criterion']=='warm_cycle' and all(r[k]==a[k] for k in ('roof_fraction','boundary','threshold_C')))
        feasible=a['status']=='FEASIBLE_UNDER_CRITERION';joint=b['status']=='FEASIBLE_UNDER_CRITERION'
        output.append(dict(physical_minutes=a['physical_minutes'],dispatch_grid=a['dispatch_grid'],scope=a['scope'],roof_fraction=a['roof_fraction'],boundary=a['boundary'],threshold_C=a['threshold_C'],mean_policy=a['policy'],mean_cost=a['asset_cost_USD'],mean_thermal_pass=a['reference_thermal_pass'],valid_tied_mean=a['any_tied_reference_valid'],warm_policy=b['policy'],warm_cost=b['asset_cost_USD'],asset_cost_increment_USD=b['asset_cost_USD']-a['asset_cost_USD'] if feasible and joint else '',battery_energy_change_kWh=b['BESS_kWh']-a['BESS_kWh'] if feasible and joint else '',status='NO_MEAN_SOLUTION' if not feasible else 'NO_WARM_SOLUTION' if not joint else 'JOINT_ALREADY_VALID' if a['reference_thermal_pass'] else 'INVALID_MEAN_RESELECTED'))
    return output
def run(profiles,minutes,mode,scope,dest,prefix,check=False):
    data,pr,sol,dt,f=candidates(profiles,minutes,mode)
    rows,ties=selection(data,pr,sol,dt,f,minutes,mode,scope)
    if check:verify_historical(rows)
    write_csv(dest/(prefix+'_selections.csv'),rows);write_csv(dest/(prefix+'_ties.csv'),ties);write_csv(dest/(prefix+'_corrections.csv'),corrections(rows))
    return rows
if __name__=='__main__':
    dest=D/'offline';dest.mkdir(exist_ok=True)
    old=load_prior(10);run(old,10,'aligned','ALL_SEVEN_POLICIES_H2',dest,'historical',True)
    three=('control','cap4','adaptive4')
    new=load_prior(5,three)
    run(new,5,'aligned','THREE_POLICIES_ONLY_H2',dest,'SR1_reselected_subset')
    run(new,5,'native','THREE_POLICIES_ONLY_H2',dest,'SR1_native_subset')
    print('72 historical contexts reproduced; 72+72 subset selections computed')

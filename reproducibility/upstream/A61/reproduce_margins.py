"""A.6.1 decision-margin postprocessing. No new simulation or optimization."""
from pathlib import Path
import pandas as pd
import numpy as np
import json
ROOT=Path(__file__).resolve().parent
I=ROOT/'inputs'; O=ROOT/'results'; O.mkdir(exist_ok=True)
Z=['CORE_ZN','PERIMETER_ZN_1','PERIMETER_ZN_2','PERIMETER_ZN_3','PERIMETER_ZN_4']
EPS=[0,0.1,0.25,0.5,1.0,2.0]
KEY=['events','roof_fraction','boundary','threshold_C']
def load(n):return pd.read_csv(I/n)
def evaluate_profile(g,dt,threshold):
    g=g.sort_values('step'); n=round(78*60/dt); n0=round(30*60/dt)
    assert len(g)==n and np.array_equal(g.step.to_numpy(),np.arange(n))
    z=g[Z].to_numpy(); warm=z.max(axis=1); mean=g.mean_C.to_numpy()
    assert np.all(np.isfinite(z)) and np.allclose(warm,g.warm_C,rtol=0,atol=1e-9)
    ex=np.maximum(warm-threshold,0)
    hit=warm>threshold
    i=int(warm.argmax())
    return dict(mean_event_peak_C=float(mean[:n0].max()),warm_event_peak_C=float(warm[:n0].max()),
       mean_cycle_peak_C=float(mean.max()),warm_cycle_peak_C=float(warm.max()),
       thermal_margin_C=float(threshold-warm.max()),warm_excess_peak_C=float(ex.max()),
       exceedance_h=float(hit.sum()*dt/60),event_exceedance_h=float(hit[:n0].sum()*dt/60),
       recovery_exceedance_h=float(hit[n0:].sum()*dt/60),
       exceedance_C_h=float(ex.sum()*dt/60),zone_exceedance_h=float((z>threshold).sum()*dt/60),
       peak_zone=Z[int(z[i].argmax())],peak_interval_end_h=(i+1)*dt/60)
def analyze(setting,city,dec,prof,dt):
    sel=dec[dec.criterion.isin(['mean_event','warm_cycle'])]
    scenario=[]; contexts=[]
    for _,r in sel.iterrows():
        if r.status!='FEASIBLE_UNDER_CRITERION':continue
        assert float(r.max_EENS_kWh)<=1e-7
        sub=prof[(prof.policy==r.policy)&prof.event.isin(r.events.split('+'))]
        ds=[]
        for (e,w),g in sub.groupby(['event','weather']):
            ds.append(dict(setting=setting,city=city,**{k:r[k] for k in KEY},criterion=r.criterion,policy=r.policy,event=e,weather=w,**evaluate_profile(g,dt,r.threshold_C)))
        assert len(ds)==2*len(r.events.split('+'))
        peak=max(ds,key=lambda q:q['warm_cycle_peak_C'])
        assert abs(peak['warm_cycle_peak_C']-r.reference_cycle_peak_C)<1e-7,(setting,city,peak,r.reference_cycle_peak_C)
        assert bool(r.reference_thermal_pass)==(peak['thermal_margin_C']>=0)
        scenario.extend(ds)
        c=dict(setting=setting,city=city,**{k:r[k] for k in KEY},criterion=r.criterion,policy=r.policy,
            cost_USD=r.asset_cost_USD, EENS_kWh=r.max_EENS_kWh, BESS_kW=r.BESS_kW,BESS_kWh=r.BESS_kWh,
            any_tied_reference_valid=r.any_tied_reference_valid,reference_thermal_pass=r.reference_thermal_pass,
            **{k:peak[k] for k in ['warm_cycle_peak_C','thermal_margin_C','warm_excess_peak_C','peak_zone','peak_interval_end_h']},
            peak_scenario=peak['event']+'/'+peak['weather'],
            mean_event_peak_C=max(q['mean_event_peak_C'] for q in ds),
            max_exceedance_h=max(q['exceedance_h'] for q in ds),
            max_event_exceedance_h=max(q['event_exceedance_h'] for q in ds),
            max_recovery_exceedance_h=max(q['recovery_exceedance_h'] for q in ds),
            max_exceedance_C_h=max(q['exceedance_C_h'] for q in ds),
            max_zone_exceedance_h=max(q['zone_exceedance_h'] for q in ds))
        c['mean_admission_margin_C']=r.threshold_C-c['mean_event_peak_C']
        c['spatial_temporal_peak_gap_C']=c['warm_cycle_peak_C']-c['mean_event_peak_C']
        # Scale 1 C: normalized margin numerically equals raw margin. Do not mix physical units.
        c['normalized_thermal_margin']=c['thermal_margin_C']/1.0
        contexts.append(c)
    return contexts,scenario
def main():
    cs=[];ss=[]
    for city in ['Phoenix','Houston']:
        a,b=analyze('10min_original',city,load(f'A41_{city}_ablation_decisions.csv'),load(f'A41_{city}_reference_profiles.csv'),10);cs+=a;ss+=b
    fine=load('H2_fine_profiles.csv').assign(event='H2')
    for setting,prefix,dt in [('5min_aligned','new_aligned',10),('5min_native','new_native',5)]:
        a,b=analyze(setting,'Houston',load(prefix+'_selections.csv'),fine[fine.setting==setting],dt);cs+=a;ss+=b
    C=pd.DataFrame(cs);S=pd.DataFrame(ss)
    C.to_csv(O/'Decision_Margins.csv',index=False,float_format='%.12g')
    S.to_csv(O/'Scenario_Exceedance.csv',index=False,float_format='%.12g')
    M=C[C.criterion=='mean_event'].copy()
    W=C[C.criterion=='warm_cycle'].copy()
    J=M.merge(W,on=['setting','city']+KEY,suffixes=('_mean','_full'),how='left',validate='one_to_one')
    J['correction_USD']=J.cost_USD_full-J.cost_USD_mean
    J['correction_pct']=100*J.correction_USD/J.cost_USD_mean
    assert (J.correction_USD.dropna()>=-1e-6).all()
    J.to_csv(O/'Paired_Decisions.csv',index=False,float_format='%.12g')
    J[(J.threshold_C==35)&(~J.reference_thermal_pass_mean)].to_csv(O/'Threshold_35_Exceedance_Audit.csv',index=False,float_format='%.12g')
    rows=[]
    for (setting,city,threshold),g in M.groupby(['setting','city','threshold_C']):
        for eps in EPS:
            x=g.thermal_margin_C
            rows.append(dict(setting=setting,city=city,threshold_C=threshold,epsilon_C=eps,contexts=len(g),strict_invalid=int((x<0).sum()),outside_band_failure=int((x < -eps).sum()),boundary=int((x.abs()<=eps).sum()),outside_band_acceptance=int((x>eps).sum())))
    # Separate H2-only subset of historical full-city results for like-for-like resolution comparison.
    for threshold,g in M[(M.setting=='10min_original')&(M.city=='Houston')&(M.events=='H2')].groupby('threshold_C'):
        for eps in EPS:
            x=g.thermal_margin_C
            rows.append(dict(setting='10min_H2',city='Houston',threshold_C=threshold,epsilon_C=eps,contexts=len(g),strict_invalid=int((x<0).sum()),outside_band_failure=int((x < -eps).sum()),boundary=int((x.abs()<=eps).sum()),outside_band_acceptance=int((x>eps).sum())))
    A=pd.DataFrame(rows)
    assert ((A.outside_band_failure+A.boundary+A.outside_band_acceptance)==A.contexts).all()
    A.to_csv(O/'Margin_Band_Sensitivity.csv',index=False)
    # Per-policy H2 physical margin, one row per setting/threshold/policy, using only distinct A/B traces.
    rows=[]
    hist=load('A41_Houston_reference_profiles.csv');hist=hist[hist.event=='H2']
    for setting,pro,dt in [('10min_H2',hist,10),('5min_aligned',fine[fine.setting=='5min_aligned'],10),('5min_native',fine[fine.setting=='5min_native'],5)]:
        for pol,g in pro.groupby('policy'):
            for theta in [32,35,38]:
                vals=[evaluate_profile(q,dt,theta) for _,q in g.groupby('weather')]
                assert len(vals)==2
                peak=max(vals,key=lambda q:q['warm_cycle_peak_C'])
                rows.append(dict(setting=setting,policy=pol,threshold_C=theta,thermal_margin_C=peak['thermal_margin_C'],warm_cycle_peak_C=peak['warm_cycle_peak_C'],mean_event_peak_C=max(v['mean_event_peak_C'] for v in vals),max_exceedance_h=max(v['exceedance_h'] for v in vals),max_exceedance_C_h=max(v['exceedance_C_h'] for v in vals)))
    pd.DataFrame(rows).to_csv(O/'H2_Policy_Margins.csv',index=False,float_format='%.12g')
    # Cross-check SR2 historical H2 representatives against R2 H2 by criterion and context.
    base=load('A41_Houston_ablation_decisions.csv'); base=base[base.events=='H2']
    new=load('historical_selections.csv')
    t=base.merge(new,on=KEY+['criterion'],suffixes=('_r2','_sr2'),validate='one_to_one')
    assert len(t)==72 and (t.status_r2==t.status_sr2).all()
    feasible=t[t.status_r2=='FEASIBLE_UNDER_CRITERION']
    assert np.allclose(feasible.asset_cost_USD_r2,feasible.asset_cost_USD_sr2,rtol=0,atol=1e-6)
    assert np.allclose(feasible.reference_cycle_peak_C_r2,feasible.reference_cycle_peak_C_sr2,rtol=0,atol=1e-7)
    # Compare all SR2 feasible representatives and ties to stated threshold and EENS.
    tie_rows=0
    for prefix in ['historical','new_aligned','new_native']:
        dec=load(prefix+'_selections.csv');ties=load(prefix+'_ties.csv')
        fs=dec[dec.status=='FEASIBLE_UNDER_CRITERION']
        assert len(fs)==60
        for _,r in fs.iterrows():
            u=ties
            for k in KEY+['criterion']:u=u[u[k]==r[k]]
            assert len(u)==int(r.tie_count) and len(u)>0
            assert (u.max_EENS_kWh<=1e-7).all()
            assert np.allclose(u.asset_cost_USD,r.asset_cost_USD,rtol=0,atol=1e-6)
            assert bool((u.warm_cycle<=r.threshold_C).any())==bool(r.any_tied_reference_valid)
            tie_rows+=len(u)
    report=dict(context_rows=len(C),scenario_rows=len(S),paired_mean_rows=len(J),historical_H2_contexts_crosschecked=len(t),SR2_tie_rows_checked=tie_rows,epsilon_C=EPS,scope='postprocessing of archived supplied-load profiles; not independent field validation, convergence, or full optimizer rerun')
    (O/'audit_summary.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
if __name__=='__main__':main()

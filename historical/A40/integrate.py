"""A40 integration of archived, already audited results; no EnergyPlus or optimization.
Usage: python integrate.py /path/to/source-zips [output-directory]
Requires pandas, numpy. Does not change source archives.
"""
import sys, zipfile, pathlib, hashlib, io, json
import numpy as np
import pandas as pd
P=pathlib.Path(sys.argv[1]); D=pathlib.Path(sys.argv[2]) if len(sys.argv)>2 else pathlib.Path(__file__).resolve().parent
D.mkdir(parents=True,exist_ok=True)
names={'dev':'Paper6_v0.4.2A03S_Scientific_Repositioning.zip','phx':'Paper6_v0.4.2A12_Phoenix_Independent_Assessment.zip','hou':'Paper6_v0.4.2A22_Houston_Independent_Assessment.zip','ret':'Paper6_v0.4.2A31S_Retail_Technical_Closure.zip','econ':'Paper6_v0.4.1_Multi_Event_Robust_Asset_Economics(1).zip'}
if not (P/names['econ']).exists(): names['econ']='Paper6_v0.4.1_Multi_Event_Robust_Asset_Economics.zip'
zs={k:zipfile.ZipFile(P/v) for k,v in names.items()}
def b(k,f):
    z=zs[k]; m=[n for n in z.namelist() if n.split('/')[-1]==f]; assert len(m)==1,(k,f,m);return z.read(m[0])
def df(k,f):return pd.read_csv(io.BytesIO(b(k,f)))
hashes=[]
for k,z in zs.items():
    assert z.testzip() is None
    s=b(k,'SHA256SUMS').decode().splitlines();root=z.namelist()[0].split('/')[0]
    for l in s:
        h,f=l.split(maxsplit=1); f=str(pathlib.PurePosixPath(f.strip().lstrip('*')))
        assert hashlib.sha256(z.read(root+'/'+f)).hexdigest()==h,(k,f)
    hashes.append(dict(dataset=k,archive=names[k],sha256=hashlib.sha256((P/names[k]).read_bytes()).hexdigest(),verified_members=len(s)))
pd.DataFrame(hashes).to_csv(D/'source_integrity.csv',index=False)
assert sum(r['verified_members'] for r in hashes)==92
keys=['events','roof_fraction','boundary','threshold_C']
rows=[];costs=[];durations=[];phase=[]
for k in ['dev','phx','hou']:
    d=df(k,'ablation_decisions.csv');m=df(k,'masking_counts.csv');t=df(k,'thermal_peaks.csv')
    assert len(d)==4*len(m)
    assert (m.mean_event-m.warm_cycle==m.spatial_only+m.recovery_only+m.both_detect+m.joint_only).all()
    a=d.query("criterion=='mean_event'").merge(d.query("criterion=='warm_cycle'"),on=keys,suffixes=('_mean','_ref'),validate='one_to_one')
    a.insert(0,'dataset',k)
    a['mean_selected']=a.status_mean.eq('FEASIBLE_UNDER_CRITERION')
    a['ref_selected']=a.status_ref.eq('FEASIBLE_UNDER_CRITERION')
    a['false_feasible']=a.mean_selected & a.reference_thermal_pass_mean.eq(False)
    a['cost_gap_USD']=(a.asset_cost_USD_ref-a.asset_cost_USD_mean).where(a.mean_selected & a.ref_selected)
    a['cost_gap_pct']=a.cost_gap_USD/a.asset_cost_USD_mean*100
    a['exceedance_C']=(a.reference_cycle_peak_C_mean-a.threshold_C).where(a.false_feasible)
    assert (a.cost_gap_USD.dropna()>=-1e-7).all()
    costs.append(a)
    for th in [None,32,35,38]:
        h=a if th is None else a[a.threshold_C==th];n=m if th is None else m[m.threshold_C==th]
        bad=h[h.false_feasible];g=bad[bad.ref_selected]
        rows.append(dict(dataset=k,threshold='all' if th is None else th,problems=len(h),joint_only_problems=int((n.joint_only>0).sum()),spatial_only_problems=int((n.spatial_only>0).sum()),mean_selected=int(h.mean_selected.sum()),false_feasible=len(bad),no_valid_tied_optimum=int(bad.any_tied_reference_valid_mean.eq(False).sum()) if k!='dev' else None,reference_selected=int(h.ref_selected.sum()),false_feasible_no_reference=len(bad)-len(g),median_cost_gap_USD=g.cost_gap_USD.median(),median_cost_gap_pct=g.cost_gap_pct.median(),max_cost_gap_USD=g.cost_gap_USD.max(),max_thermal_exceedance_C=bad.exceedance_C.max()))
    f=d.query("criterion=='warm_cycle' and status=='FEASIBLE_UNDER_CRITERION'").copy()
    dur=f.BESS_kWh/f.BESS_kW.replace(0,np.nan)
    durations.append(dict(dataset=k,n_reference_optima=len(f),n_positive_battery=int(dur.notna().sum()),n_over_8h=int((dur>8).sum()),min_h=dur.min(),median_h=dur.median(),max_h=dur.max()))
    phase.append(dict(dataset=k,profiles=len(t),recovery_peak_later=int((t.warm_recovery>t.warm_event).sum())))
pd.DataFrame(rows).to_csv(D/'integrated_decision_summary.csv',index=False)
pd.concat(costs,ignore_index=True).to_csv(D/'matched_criterion_costs.csv',index=False)
pd.DataFrame(durations).to_csv(D/'battery_duration_audit.csv',index=False)
pd.DataFrame(phase).to_csv(D/'recovery_summary.csv',index=False)
pp=df('phx','frozen_replay_reproduced.csv');hh=df('hou','frozen_replay_reproduced.csv')
join=['source','source_row','training','mode','event','weather','condition']
pair=pp.merge(hh,on=join,suffixes=('_P','_H'),validate='one_to_one')
assert len(pair)==len(pp)==len(hh)==444
for c in ['roof_fraction','boundary','threshold_C','policy','roof_kWp','BESS_kW','BESS_kWh','asset_cost_USD']:
    a=pair[c+'_P'];b0=pair[c+'_H']
    assert (a==b0).all() if a.dtype=='object' else np.allclose(a,b0,atol=1e-10,rtol=0)
assert pair.thermal_pass_P.all() and pair.thermal_pass_H.all()
pair.groupby(['condition','feasible_P','feasible_H']).size().rename('n').reset_index().to_csv(D/'paired_transfer_summary.csv',index=False)
pair.groupby(['source','training','mode','condition'])[['feasible_P','feasible_H']].agg(['sum','count']).to_csv(D/'transfer_by_design_family.csv')
g=df('ret','gate_decomposition.csv')
assert len(g)==7 and g.quantitative_pass.all() and not g.gate_pass.any()
g.to_csv(D/'retail_gate_retained.csv',index=False)
sens=df('hou','threshold_sensitivity.csv').query('joint_only>0')
sens.to_csv(D/'houston_positive_sensitivity_only.csv',index=False)
assert len(sens)==5 and (sens.threshold_C==31.95).all()
print('Five archive manifests: 92/92. 198 design problems, 792 criterion rows. 444 matched transfer pairs. Retail failure preserved. No new simulations.')

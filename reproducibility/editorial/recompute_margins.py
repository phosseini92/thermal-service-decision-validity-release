from pathlib import Path
import pandas as pd
out=Path(__file__).resolve().parents[1]
E=out/"editorial"; D=out/"evidence"
# Independent descriptive decision-margin audit. Preserve all eligible rows, not only failures.
rows=[]
for label, path in [(c+' original 10 min',D/f'R2/data/A41_{c}_ablation_decisions.csv') for c in ['Phoenix','Houston']]+[(f'H2 {n}',D/f'SR2/{n}_selections.csv') for n in ['historical','new_aligned','new_native']]:
 d=pd.read_csv(path); q=d[(d.threshold_C==35)&(d.status=='FEASIBLE_UNDER_CRITERION') & (d.criterion=='mean_event')].copy(); w=d[(d.threshold_C==35)&(d.criterion=='warm_cycle')];
 for _,r in q.iterrows():
  z=w[(w.events==r.events)&(w.roof_fraction==r.roof_fraction)&(w.boundary==r.boundary)]; assert len(z)==1; z=z.iloc[0];
  margin=35-r.reference_cycle_peak_C; assert (margin>=0)==bool(r.reference_thermal_pass)
  rows.append(dict(setting=label,events=r.events,roof_fraction=r.roof_fraction,boundary=r.boundary,policy=r.policy,mean_peak_C=r.reference_cycle_peak_C,signed_margin_C=margin,margin_band_0p5=abs(margin)<=.5,reference_pass=bool(r.reference_thermal_pass),corrected_policy=z.policy,corrected_margin_C=35-z.reference_cycle_peak_C,asset_cost_USD=r.asset_cost_USD,corrected_cost_USD=z.asset_cost_USD,source=str(path.relative_to(out))))
marg=pd.DataFrame(rows); marg.to_csv(E/'Decision_Margins_A61R1.csv',index=False)
summary=[]
for label,g in marg.groupby('setting',sort=False):
 bad=g[~g.reference_pass]; summary.append(dict(setting=label,eligible=len(g),invalid=len(bad),min_exceedance_C=-bad.signed_margin_C.max(),max_exceedance_C=-bad.signed_margin_C.min(),invalid_within_0p5_C=int(bad.margin_band_0p5.sum()),corrected_min_margin_C=bad.corrected_margin_C.min(),corrected_max_margin_C=bad.corrected_margin_C.max()))
summary=pd.DataFrame(summary); summary.to_csv(E/'Decision_Margin_Summary_A61R1.csv',index=False)
# Duration audit for each original profile; discrete interval count, not contiguous duration.
durations=[]
for c in ['Phoenix','Houston']:
 p=pd.read_csv(D/f'R2/data/A41_{c}_reference_profiles.csv'); assert p.step.min()==0 and p.step.max()==467
 for (ev,weather,policy),g in p.groupby(['event','weather','policy']):
  assert len(g)==468
  durations.append(dict(city=c,event=ev,weather=weather,policy=policy,peak_C=g.warm_C.max(),hours_warmest_zone_above_35=(g.warm_C>35).sum()/6,source=f'evidence/R2/data/A41_{c}_reference_profiles.csv'))
pd.DataFrame(durations).to_csv(E/'Threshold_35_Exceedance_A61R1.csv',index=False)

print(summary.to_string(index=False))

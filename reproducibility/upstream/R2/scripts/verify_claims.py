"""Recheck Discussion numerical statements from archived A52 CSVs. No simulations."""
from pathlib import Path
import pandas as pd
D=Path(__file__).resolve().parent.parent/'data'
def rd(n): return pd.read_csv(D/n)
m=rd('A40_matched_criterion_costs.csv')
for city,n,n35,median in [('phx',32,15,22645),('hou',22,8,18441)]:
 q=m[m.dataset.eq(city)]
 assert len(q)==72 and q.mean_selected.sum()==60 and q.false_feasible.sum()==n
 z=q[q.threshold_C.eq(35)]
 assert len(z)==24 and z.mean_selected.sum()==20 and z.false_feasible.sum()==n35
 assert round(z[z.false_feasible].cost_gap_USD.median())==median
q=m[m.dataset.isin(['phx','hou']) & m.false_feasible]
assert len(q)==54
assert ((q.cost_gap_USD>1e-7)&q.ref_selected).sum()==51
assert ((q.cost_gap_USD.abs()<=1e-7)&q.ref_selected).sum()==1
assert (~q.ref_selected).sum()==2
assert (q[q.threshold_C.eq(35)].cost_gap_USD>0).all()
s=rd('A40_integrated_decision_summary.csv').query("threshold=='all'").set_index('dataset')
assert tuple(s.loc[['dev','phx','hou'],'joint_only_problems'])==(20,0,0)
assert tuple(s.loc[['dev','phx','hou'],'problems'])==(54,72,72)
for n,count in [('A12_thermal_peaks.csv',9),('A22_thermal_peaks.csv',17)]:
 p=rd(n)
 assert len(p)==42 and (p.warm_cycle-p.warm_event>1e-8).sum()==count
 for mode in ('mean','warm'):
  assert not ((p[f'{mode}_event']<=35)&(p[f'{mode}_cycle']>35)).any()
for n,nom,stress in [('A12_frozen_replay_reproduced.csv',176,49),('A22_frozen_replay.csv',84,13)]:
 p=rd(n)
 assert len(p)==444
 assert p.thermal_pass.all()
 assert p.groupby('condition').size().eq(222).all()
 assert p.groupby('condition').feasible.sum().to_dict()=={'nominal':nom,'combined_stress':stress}
t=rd('A41_bidirectional_transfer.csv')
assert len(t)==118
assert t.groupby(['source','transfer_status']).size().to_dict()=={('Houston','ELECTRICAL_FAIL'):22,('Houston','FEASIBLE'):6,('Houston','THERMAL_FAIL'):31,('Phoenix','ELECTRICAL_FAIL'):50,('Phoenix','FEASIBLE'):9}
assert t.query("threshold_C==35 and transfer_status=='FEASIBLE'").groupby('source').size().to_dict()=={'Houston':1,'Phoenix':2}
assert (t.query("source=='Houston' and transfer_status=='ELECTRICAL_FAIL'").min_thermal_margin_C<0).sum()==9
z=rd('A41_swap_by_design.csv')
for city,n,load,solar in [('Phoenix',50,5,50),('Houston',22,22,13)]:
 a=z[(z.source==city)&z.both_fail]
 assert len(a)==n and a.load_only_fail.sum()==load and a.solar_only_fail.sum()==solar
e=rd('A41_economic_summary.csv')
for city,mi,ma,full,invalid in [('Phoenix',31,32,46,25),('Houston',21,22,47,17)]:
 p=e[e.city.eq(city)&e.model.ne('duration_8h')]
 assert len(p)==14 and p.mean_selected.eq(60).all() and (p.mean_invalid.min(),p.mean_invalid.max())==(mi,ma)
 a=e[e.city.eq(city)&e.model.eq('duration_8h')].iloc[0]
 assert (a.warm_selected,a.mean_invalid,a.mean_selected)==(full,invalid,48)
tied=rd('A41_tied_optimum_transfer.csv')
assert len(tied)==156
print('PASS: counts, primary correction medians, negative replication, recovery, frozen replay, transfer, conditional substitutions, and cost sensitivity.')

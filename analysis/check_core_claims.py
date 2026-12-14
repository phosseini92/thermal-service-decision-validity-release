from pathlib import Path
import pandas as pd
D=Path(__file__).resolve().parents[1]/'evidence'
c=pd.read_csv(D/'criterion_counts.csv'); f=pd.read_csv(D/'invalid_choice_corrections.csv'); p=pd.read_csv(D/'paired_correction_sensitivity.csv'); z=pd.read_csv(D/'transfer_sensitivity_rows.csv'); n=pd.read_csv(D/'native_reaudit_current.csv'); h=pd.read_csv(D/'historical_comparison.csv')
assert c.selected.sum()==120 and c.invalid.sum()==54 and c.full_selected.sum()==118
q=f[f.false_feasible]; r=q[q.ref_selected]; assert len(q)==54 and len(r)==52 and (r.cost_gap_USD>1e-7).sum()==51
assert (r.policy_mean!=r.policy_ref).all() and (r.BESS_kWh_ref<r.BESS_kWh_mean).sum()==3
assert p.query('setting=="10min_original" and threshold_C==35 and epsilon_C==0.5').robust_correction.sum()==10
assert z.query('epsilon_C==0.5').classification.value_counts().to_dict()=={'ELECTRICAL_FAIL':72,'INVALID':23,'INDETERMINATE':12,'VALID':11}
assert len(n)==6 and n.sizing_differences.eq(0).all() and n[['zone','facility','hvac','mean','warm']].max().max()<=1e-6
assert len(h)==9 and h.identical.all()
print('PASS: core decision counts, correction disposition, conditional transfer, native comparison records and historical hash comparisons. This script checks archived tables; it does not execute EnergyPlus.')

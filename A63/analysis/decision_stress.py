"""Deterministic conditional temperature-margin stress test; no probability or calibration.
Run from any directory. Repeated settings/thresholds are not independent samples.
"""
from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[2]; OUT=ROOT/'A63/results'; OUT.mkdir(exist_ok=True)
D=ROOT/'reproducibility/upstream/A61/results'; R=ROOT/'reproducibility/upstream/R2/data'
EPS=[0,.1,.25,.5,1,2]
KEY=['setting','city','events','roof_fraction','boundary','threshold_C']
def classify(m,e):
    if pd.isna(m): return 'NO_NOMINAL_SOLUTION'
    # full requirement T <= threshold; equality passes
    return 'INVALID' if m < -e else 'VALID' if m >= e else 'INDETERMINATE'
def summarize(d,groups,column):
    o=d.groupby(groups+[column]).size().unstack(fill_value=0).reindex(columns=['INVALID','INDETERMINATE','VALID','NO_NOMINAL_SOLUTION'],fill_value=0).reset_index()
    o['total']=o.iloc[:,-4:].sum(axis=1); return o
m=pd.read_csv(D/'Decision_Margins.csv'); p=pd.read_csv(D/'Paired_Decisions.csv'); t=pd.read_csv(R/'A41_bidirectional_transfer.csv')
assert len(m)==298 and len(p)==150 and len(t)==118
assert not m.duplicated(KEY+['criterion']).any() and not p.duplicated(KEY).any()
assert m.EENS_kWh.eq(0).all() and np.allclose(m.threshold_C-m.warm_cycle_peak_C,m.thermal_margin_C,atol=1e-8,rtol=0)
assert (m.thermal_margin_C.ge(0)==m.reference_thermal_pass).all()
rows=[]; pairs=[]; transfers=[]
for e in EPS:
    q=m.assign(epsilon_C=e); q['classification']=q.thermal_margin_C.map(lambda x:classify(x,e)); rows.append(q)
    q=p.assign(epsilon_C=e); q['original_class']=q.thermal_margin_C_mean.map(lambda x:classify(x,e)); q['replacement_class']=q.thermal_margin_C_full.map(lambda x:classify(x,e)); q['robust_correction']=(q.original_class=='INVALID')&(q.replacement_class=='VALID'); pairs.append(q)
    q=t.assign(epsilon_C=e); q['classification']=np.where(q.transfer_status.eq('ELECTRICAL_FAIL'),'ELECTRICAL_FAIL',q.min_thermal_margin_C.map(lambda x:classify(x,e))); transfers.append(q)
d=pd.concat(rows); b=pd.concat(pairs); z=pd.concat(transfers)
assert len(d)==298*len(EPS) and len(b)==150*len(EPS)
assert ((b.query('epsilon_C==0 and setting=="10min_original"').original_class=='INVALID').sum()==54)
assert (z.query('epsilon_C==0').classification.value_counts().to_dict()=={'ELECTRICAL_FAIL':72,'INVALID':31,'VALID':15})
s=summarize(d,['setting','city','criterion','threshold_C','epsilon_C'],'classification'); s.to_csv(OUT/'margin_sensitivity_summary.csv',index=False)
d.to_csv(OUT/'margin_sensitivity_rows.csv',index=False)
b.to_csv(OUT/'paired_correction_sensitivity.csv',index=False)
z.to_csv(OUT/'transfer_sensitivity_rows.csv',index=False)
z.groupby(['source','destination','threshold_C','epsilon_C','classification']).size().rename('count').reset_index().to_csv(OUT/'transfer_sensitivity_summary.csv',index=False)
c=b[b.original_class=='INVALID'].groupby(['setting','city','threshold_C','epsilon_C','replacement_class']).agg(count=('policy_mean','size'),median_nominal_cost_gap_USD=('correction_USD','median')).reset_index();c.to_csv(OUT/'correction_sensitivity_summary.csv',index=False)
# Figure: nominal mean-event selections at primary threshold; separate native/aligned H2, no pooling.
f=s.query('criterion=="mean_event" and threshold_C==35'); panels=[('10min_original','Phoenix','Phoenix | original 10 min'),('10min_original','Houston','Houston | original 10 min'),('5min_aligned','Houston','Houston H2 | aligned'),('5min_native','Houston','Houston H2 | native 5 min')]
fig,axs=plt.subplots(2,2,figsize=(10,6.6),sharex=True,layout='constrained')
colors={'INVALID':'#b34c43','INDETERMINATE':'#c39a45','VALID':'#277b73'}
for ax,(setting,city,title) in zip(axs.flat,panels):
    q=f[(f.setting==setting)&(f.city==city)].sort_values('epsilon_C'); base=np.zeros(len(q))
    for k in colors:
        v=q[k].to_numpy(); ax.bar(range(len(q)),v,bottom=base,label=k.title(),color=colors[k]);base+=v
    ax.set_title(title);ax.set_xticks(range(len(q)),[str(x) for x in EPS]);ax.set_ylabel('Design contexts');ax.set_ylim(0,max(base)*1.12);ax.spines[['top','right']].set_visible(False)
fig.supxlabel('Hypothetical symmetric temperature error bound (°C)'); handles,labels=axs[0,0].get_legend_handles_labels();fig.legend(handles,labels,loc='outside upper center',ncols=3,frameon=False);fig.savefig(OUT/'decision_margin_stress.png',dpi=300);fig.savefig(OUT/'decision_margin_stress.svg');plt.close(fig)
# diagnostic map: signed thermal margin vs cost correction; observed points, not fitted boundary
q=p.query('setting=="10min_original" and threshold_C==35').copy();fig,ax=plt.subplots(figsize=(8,4.7),layout='constrained')
ax.axvspan(-.5,.5,color='#c39a45',alpha=.15,label='±0.5 °C illustrative band');ax.axvline(0,color='black',lw=1);ax.axhline(0,color='grey',lw=.8)
for city,color,marker in [('Phoenix','#ac493d','o'),('Houston','#267b83','s')]:
    x=q[q.city==city];ax.scatter(x.thermal_margin_C_mean,x.correction_USD/1000,label=city,c=color,marker=marker,alpha=.72,edgecolor='white',linewidth=.5)
ax.set(xlabel='Nominal signed margin of mean-event selection (°C)',ylabel='Nominal correction cost (thousand USD)');ax.legend(frameon=False);ax.spines[['top','right']].set_visible(False);fig.savefig(OUT/'diagnostic_margin_cost_map.png',dpi=300);fig.savefig(OUT/'diagnostic_margin_cost_map.svg');plt.close(fig)
print(s.query('criterion=="mean_event" and threshold_C==35 and epsilon_C in [0,0.25,0.5,1]').to_string(index=False));print('\nPRIMARY ORIGINAL ALL THRESHOLDS:');print(s.query('setting=="10min_original" and criterion=="mean_event"').groupby('epsilon_C')[['INVALID','INDETERMINATE','VALID']].sum());print('\nROBUST CORRECTIONS:');print(b.query('setting=="10min_original" and threshold_C==35').groupby(['city','epsilon_C']).robust_correction.sum());print('\nTRANSFER:');print(z.groupby(['epsilon_C','classification']).size().unstack(fill_value=0));print('PASS: consistency and nominal reference checks')

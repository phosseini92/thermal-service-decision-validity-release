from pathlib import Path
import numpy as np,pandas as pd,matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
ROOT=Path(__file__).resolve().parent; R=ROOT/'results'; F=ROOT/'figures'; F.mkdir(exist_ok=True)
plt.rcParams.update({'font.size':9,'pdf.fonttype':42,'ps.fonttype':42,'axes.spines.top':False,'axes.spines.right':False})
a=pd.read_csv(R/'exact_regimes.csv',float_precision='round_trip'); p=pd.read_csv(R/'policy_thresholds.csv',float_precision='round_trip'); keys=['city','events','roof_fraction','boundary','initial_SOC']; n=0
for k,g in a.groupby(keys):
 h=p.set_index(keys).sort_index().loc[k];g=g.sort_values('lower_C'); assert g.lower_C.iloc[0]==-np.inf and g.upper_C.iloc[-1]==np.inf and np.array_equal(g.lower_C.iloc[1:].to_numpy(),g.upper_C.iloc[:-1].to_numpy())
 for r in g.itertuples():
  t=(r.lower_C+r.upper_C)/2 if np.isfinite(r.lower_C) and np.isfinite(r.upper_C) else r.upper_C-1 if not np.isfinite(r.lower_C) else r.lower_C+1
  for m,col in [('mean_event','mean'),('warm_cycle','warm')]:
   best=h.loc[h[m]<=t,'min_electrical_cost_USD'].min();v=getattr(r,col+'_cost_USD');assert (pd.isna(best) and pd.isna(v)) or abs(best-v)<1e-7,(k,t,best,v);n+=1
# margins in exact regimes are evaluated at lower endpoint or first finite cut minus 1. Rename to avoid misinterpretation.
a.insert(7,'evaluation_C',np.where(np.isfinite(a.lower_C),a.lower_C,a.upper_C-1));a=a.rename(columns={'mean_margin_C':'mean_margin_at_evaluation_C','warm_margin_C':'warm_margin_at_evaluation_C','pair_robust_0p5':'pair_robust_0p5_at_evaluation'});a.to_csv(R/'exact_regimes_qualified.csv',index=False)
print('independent midpoint cost checks',n)
colors={'NO_RELAXED_SOLUTION':'#d9dde2','NO_FULL_SOLUTION':'#6c7179','REPRESENTATIVE_VALID':'#27786f','EQUAL_COST_VALID_TIE':'#d2a23c','ALL_RELAXED_OPTIMA_INVALID':'#b64b42'}
labels={'NO_RELAXED_SOLUTION':'No relaxed solution','NO_FULL_SOLUTION':'No full solution','REPRESENTATIVE_VALID':'Representative valid','EQUAL_COST_VALID_TIE':'Valid equal-cost tie','ALL_RELAXED_OPTIMA_INVALID':'All relaxed optima invalid'}
fig,axes=plt.subplots(1,2,figsize=(10.8,7.4),sharey=True)
for ax,city in zip(axes,['Phoenix','Houston']):
 rows=list(a[a.city==city].groupby(['events','roof_fraction','boundary'],sort=True)); names=[]
 for i,(k,g) in enumerate(rows):
  names.append(f'{k[0].replace("H1+H2+H3","Joint")} | {int(k[1]*100)}% | {"30 h" if k[2]=="grid_restored" else "78 h"}')
  for r in g.itertuples():
   l=max(26,r.lower_C);u=min(40,r.upper_C)
   if u>l:ax.barh(i,u-l,left=l,height=.78,color=colors[r.regime],linewidth=0)
 ax.set(xlim=(26,40),xlabel='Prescribed dry-bulb limit (°C)',title=city,yticks=np.arange(len(names)),yticklabels=names);ax.axvline(35,ls='--',c='black',lw=.8);ax.invert_yaxis() if ax==axes[0] else None
fig.legend([Patch(color=colors[k]) for k in colors],[labels[k] for k in colors],loc='lower center',ncol=3,frameon=False,bbox_to_anchor=(.5,.005));fig.subplots_adjust(left=.22,right=.98,bottom=.12,top=.94,wspace=.12)
for ext in ['pdf','png']:fig.savefig(F/f'R1_decision_regimes.{ext}',dpi=350,bbox_inches='tight');plt.close(fig) if ext=='png' else None
f=pd.read_csv(R/'frozen_SOC_replay.csv');f=f[(f.criterion=='warm_cycle')&(f.threshold_C==35)]; s=pd.read_csv(R/'summary.csv');s=s[(s.model=='base')&(s.threshold_C==35)];fig,axes=plt.subplots(1,2,figsize=(8.6,3.4));
for city,color in [('Phoenix','#b76b27'),('Houston','#28629b')]:
 g=f[f.city==city].groupby('initial_SOC').full_pass.sum();h=s[s.city==city].set_index('initial_SOC').full_feasible;axes[0].plot(g.index*100,g,'o-',color=color,label=city);axes[1].plot(h.index*100,h,'o-',color=color,label=city)
for ax,title in zip(axes,['(a) Fixed 90%-SOC designs','(b) Reoptimized at each SOC']):ax.set(title=title,xlabel='Initial state of charge (%)',ylabel='Valid design contexts',xticks=[50,70,90],ylim=(0,24.7));ax.grid(alpha=.2);ax.legend(frameon=False)
fig.tight_layout();
for ext in ['pdf','png']:fig.savefig(F/f'R1_SOC_robustness.{ext}',dpi=350,bbox_inches='tight')
plt.close(fig)

# Adjacent invalid partitions are merged into connected bands (not treated as independent samples).
a['invalid']=a.regime.eq('ALL_RELAXED_OPTIMA_INVALID'); rows=[]
for k,g in a.groupby(keys[:4]):
 g=g.sort_values('lower_C');rows.append(dict(zip(keys[:4],k),n_invalid_bands=int((g.invalid&~g.invalid.shift(fill_value=False)).sum()),width=(g.loc[g.invalid,'upper_C']-g.loc[g.invalid,'lower_C']).sum()))
pd.DataFrame(rows).to_csv(R/'invalid_band_summary.csv',index=False)

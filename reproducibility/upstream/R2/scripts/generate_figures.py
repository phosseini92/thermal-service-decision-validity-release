from pathlib import Path
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
import json
D=Path(__file__).resolve().parent.parent; F=D/'figures'; F.mkdir(exist_ok=True)
def read(stage,name): return pd.read_csv(D/'data'/f'{stage}_{name}')
def save(fig,n):
    fig.savefig(F/f'Fig{n}.pdf',bbox_inches='tight',pad_inches=.08)
    fig.savefig(F/f'Fig{n}.png',dpi=600,bbox_inches='tight',pad_inches=.08)
    plt.close(fig)
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42,'axes.labelsize':9,'axes.titlesize':10,'legend.fontsize':8})
blue='#245477'; orange='#C66A28'; green='#397C77'; gray='#A0A7AD'; dark='#333333'
cities=['Phoenix','Houston']; colors=[blue,orange]
m=read('A40','matched_criterion_costs.csv'); m=m[m.dataset.isin(['phx','hou'])].copy()
m['city']=m.dataset.map({'phx':'Phoenix','hou':'Houston'})
tr=read('A41','bidirectional_transfer.csv')
ec=read('A41','economic_summary.csv')
re=read('A41','reoptimized_decisions.csv')
sw=read('A41','swap_by_design.csv')
fr={ 'Phoenix':read('A12','frozen_replay_reproduced.csv'),'Houston':read('A22','frozen_replay.csv')}
peaks={'Phoenix':read('A12','thermal_peaks.csv'),'Houston':read('A22','thermal_peaks.csv')}
pr={c:read('A41',c+'_reference_profiles.csv') for c in cities}
summ=read('A40','integrated_decision_summary.csv')
# numerical summaries
counts=m.groupby(['city','threshold_C']).agg(contexts=('mean_selected','size'),selected=('mean_selected','sum'),invalid=('false_feasible','sum'),full_selected=('ref_selected','sum')).reset_index()
assert counts.invalid.sum()==54 and counts.selected.sum()==120
assert counts.query('threshold_C==35').invalid.sum()==23
invalid=m[m.false_feasible].copy()
invalid['correction_class']=np.where(~invalid.ref_selected,'No full-criterion solution',np.where(invalid.cost_gap_USD.abs()<=1e-7,'Equal-cost alternative','Positive correction'))
assert invalid.correction_class.value_counts().to_dict()=={'Positive correction':51,'No full-criterion solution':2,'Equal-cost alternative':1}
counts.to_csv(D/'criterion_counts.csv',index=False); invalid.to_csv(D/'invalid_choice_corrections.csv',index=False)
tr['failure_class']=np.where(tr.transfer_status=='ELECTRICAL_FAIL',np.where(tr.min_thermal_margin_C< -1e-7,'Electrical + conditional thermal violation','Electrical only'),np.where(tr.transfer_status=='THERMAL_FAIL','Thermal only','Retained'))
print(tr.transfer_status.value_counts().to_dict(),tr.groupby(['source','failure_class']).size().to_dict())
assert len(tr)==118
tr.groupby(['source','threshold_C','failure_class']).size().rename('n').reset_index().to_csv(D/'transfer_counts.csv',index=False)
frozen=pd.concat([v.assign(city=k) for k,v in fr.items()])
fs=frozen.groupby(['city','condition']).agg(rows=('feasible','size'),passed=('feasible','sum'),electrical_pass=('electrical_pass','sum'),thermal_pass=('thermal_pass','sum')).reset_index()
fs.to_csv(D/'frozen_replay_summary.csv',index=False)
assert fs.passed.sum()==322
# Fig1 conceptual workflow
fig,ax=plt.subplots(figsize=(7.2,3.7)); ax.axis('off')
def box(x,y,w,h,text,fc='white'):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=.01',ec=blue,fc=fc,lw=1,transform=ax.transAxes))
    ax.text(x+w/2,y+h/2,text,ha='center',va='center',transform=ax.transAxes,fontsize=9)
def arrow(x,y,xx,yy):
    ax.annotate('',xy=(xx,yy),xytext=(x,y),xycoords=ax.transAxes,arrowprops={'arrowstyle':'->','color':dark,'lw':1})
box(.28,.80,.44,.15,'2023 Phoenix development\nTwo historical weather windows')
box(.33,.60,.34,.12,'Frozen protocol and designs','#E9F0F5')
arrow(.5,.8,.5,.72)
box(.03,.34,.43,.17,'2024 Phoenix\n48 runs; 42 scientific profiles')
box(.54,.34,.43,.17,'2024 Houston\n48 runs; 42 scientific profiles')
arrow(.5,.6,.245,.51); arrow(.5,.6,.755,.51)
box(.03,.08,.43,.16,'Frozen-design replay\nOut-of-event and climate transfer')
box(.54,.08,.43,.16,'Local 2024 redesign and transfer\nRetrospective diagnostics')
arrow(.245,.34,.245,.24); arrow(.755,.34,.755,.24)
ax.text(.5,.01,'Common building and equipment; no field validation',ha='center',transform=ax.transAxes,fontsize=8)
save(fig,1)
# Fig2 factorial schematic
fig,ax=plt.subplots(figsize=(7.2,3.1)); ax.axis('off')
for x,y,txt,fc in [(.05,.58,'F00: mean / event\n30 h, area-weighted mean','white'),(.55,.58,'F10: warmest / event\n30 h, maximum zone','white'),(.05,.14,'F01: mean / full cycle\n78 h, area-weighted mean','white'),(.55,.14,'F11: warmest / full cycle\n78 h, maximum zone','#E3F0ED')]:
 box(x,y,.4,.23,txt,fc)
arrow(.45,.695,.55,.695); arrow(.45,.255,.55,.255); arrow(.25,.58,.25,.37); arrow(.75,.58,.75,.37)
ax.text(.5,.93,'Identical thermal trajectories, electrical feasible set and cost function',ha='center',transform=ax.transAxes,fontsize=10)
ax.text(.5,.02,'Arrows indicate tightening of prescribed service requirements, not a change in physics.',ha='center',transform=ax.transAxes,fontsize=8)
save(fig,2)
# Fig3 primary and sensitivity + negative result
fig,axs=plt.subplots(1,3,figsize=(7.6,3.0),gridspec_kw={'width_ratios':[1,1.65,1.35]},layout='constrained')
for j,c in enumerate(cities):
 r=counts[(counts.city==c)&(counts.threshold_C==35)].iloc[0]; axs[0].bar(j,100*r.invalid/r.selected,color=colors[j],width=.6); axs[0].text(j,100*r.invalid/r.selected+3,f'{r.invalid}/{r.selected}',ha='center')
axs[0].set(xticks=[0,1],xticklabels=['PHX','HOU'],ylim=(0,105),ylabel='Invalid mean selections (%)',title='(a) Primary: 35 °C')
for j,c in enumerate(cities):
 r=counts[(counts.city==c)&(counts.threshold_C!=35)].sort_values('threshold_C'); x=np.arange(2)+(j-.5)*.33; y=100*r.invalid/r.selected
 axs[1].bar(x,y,width=.32,color=colors[j],label=c)
 for xx,yy,n,den in zip(x,y,r.invalid,r.selected): axs[1].text(xx,yy+3,f'{n}/{den}',ha='center',fontsize=8)
axs[1].set(xticks=[0,1],xticklabels=['32 °C','38 °C'],ylim=(0,105),title='(b) Sensitivity'); axs[1].legend(loc='upper right',frameon=False)
r=summ[summ.threshold.astype(str)=='all']; vals=r.joint_only_problems/r.problems*100
axs[2].bar(range(3),vals,color=[gray,blue,orange]); 
for j,(_,v) in enumerate(r.iterrows()): axs[2].text(j,vals.iloc[j]+2,f'{v.joint_only_problems}/{v.problems}',ha='center',fontsize=8)
axs[2].set(xticks=range(3),xticklabels=['Dev.','PHX','HOU'],ylim=(0,65),ylabel='Joint-only contexts (%)',title='(c) Negative replication')
save(fig,3)
# Fig4 deterministic examples maximum late peak per city + largest primary invalid criterion violation per city
fig,axs=plt.subplots(2,2,figsize=(7.6,5.3),layout='constrained',sharex=True)
chosen=[]
for j,c in enumerate(cities):
 pp=peaks[c].assign(delay=lambda x:x.warm_cycle-x.warm_event).sort_values(['delay','event','weather','policy'],ascending=[False,True,True,True])
 late=pp.iloc[0]
 # choose greatest warm-cycle peak among profiles where mean event <=35 and warm-cycle>35
 eligible=pp[(pp.mean_event<=35)&(pp.warm_cycle>35)].sort_values('warm_cycle',ascending=False)
 spatial=eligible.iloc[0]
 for i,(rr,desc) in enumerate([(spatial,'Spatial exceedance'),(late,'Largest delayed peak')]):
  ax=axs[i,j]; t=pr[c]; t=t[(t.event==rr.event)&(t.weather==rr.weather)&(t.policy==rr.policy)].sort_values('step'); assert len(t)==468
  x=(t.step.to_numpy()+1)/6
  for col in ['CORE_ZN','PERIMETER_ZN_1','PERIMETER_ZN_2','PERIMETER_ZN_3','PERIMETER_ZN_4']: ax.plot(x,t[col],c=gray,lw=.65,alpha=.8)
  ax.plot(x,t.mean_C,c=blue,lw=1.4,label='Area-weighted mean')
  ax.plot(x,t.warm_C,c=orange,lw=1.4,label='Warmest zone')
  ax.axvspan(30,78,color=green,alpha=.08); ax.axvline(30,c=dark,lw=.7,ls='--'); ax.axhline(35,c=dark,lw=.7,ls=':')
  ax.set_title(f'({chr(97+i*2+j)}) {c}: {rr.event} {rr.weather}, {rr.policy}\n{desc}',fontsize=9)
  ax.set_ylabel('Zone air temperature (°C)'); ax.set_xlim(0,78)
  if i==1:ax.set_xlabel('Hours after disruption start')
  chosen.append({'city':c,'purpose':desc,'event':rr.event,'weather':rr.weather,'policy':rr.policy,'mean_event':rr.mean_event,'warm_event':rr.warm_event,'warm_cycle':rr.warm_cycle,'delay_C':rr.delay})

pd.DataFrame(chosen).to_csv(D/'figure4_example_selection.csv',index=False)
save(fig,4)
# Fig5 paired freeze, directional transfer and swaps
fig,axs=plt.subplots(1,3,figsize=(7.8,3.15),layout='constrained',gridspec_kw={'width_ratios':[1,1.35,1.15]})
for j,c in enumerate(cities):
 r=fs[fs.city==c].set_index('condition').loc[['nominal','combined_stress']]
 x=np.arange(2)+(j-.5)*.35; y=100*r.passed/r.rows
 axs[0].bar(x,y,width=.34,color=colors[j],label=c)
 for xx,yy,n in zip(x,y,r.passed):axs[0].text(xx,yy+2,str(n),ha='center',fontsize=8)
axs[0].set(xticks=[0,1],xticklabels=['Nominal','Stress'],ylabel='Feasible replay rows (%)',ylim=(0,105),title='(a) Frozen 2023 designs'); axs[0].legend(frameon=False,fontsize=7)
classes=['Retained','Electrical only','Electrical + conditional thermal violation','Thermal only']
clrs=[green,gray,'#6B7785',orange]; bottoms=np.zeros(2)
for cc,co in zip(classes,clrs):
 vv=np.array([sum((tr.source==c)&(tr.failure_class==cc)) for c in cities])
 axs[1].bar([0,1],vv,bottom=bottoms,color=co,width=.62,label=cc.replace(' + conditional thermal violation',' + conditional T'))
 for j,v in enumerate(vv):
  if v: axs[1].text(j,bottoms[j]+v/2,str(v),ha='center',va='center',color='white' if co!=gray else dark,fontsize=9)
 bottoms+=vv
axs[1].set(xticks=[0,1],xticklabels=['PHX→HOU','HOU→PHX'],ylim=(0,65),ylabel='Design contexts',title='(b) Local-optimum transfer')
axs[1].legend(loc='upper center',bbox_to_anchor=(.5,-.12),frameon=False,fontsize=7)
for j,c in enumerate(cities):
 r=sw[sw.source==c]; vv=[r.load_only_fail.sum(),r.solar_only_fail.sum(),r.both_fail.sum()]
 x=np.arange(3)+(j-.5)*.35; axs[2].bar(x,vv,width=.34,color=colors[j])
 for xx,v in zip(x,vv):axs[2].text(xx,v+1,str(v),ha='center',fontsize=8)
axs[2].set(xticks=range(3),xticklabels=['Load','Solar','Full transfer'],ylim=(0,67),ylabel='Electrical failure contexts',title='(c) Artificial substitutions')
save(fig,5)
# Fig6 cost, sensitivity and duration restriction
fig,axs=plt.subplots(2,2,figsize=(7.6,5.5),layout='constrained')
for j,c in enumerate(cities):
 r=invalid[(invalid.city==c)&(invalid.threshold_C==35)&(invalid.ref_selected)]
 x=np.arange(len(r)); vals=np.sort(r.cost_gap_USD.to_numpy()/1000)
 axs[0,0].scatter(np.full(len(vals),j)+np.linspace(-.1,.1,len(vals)),vals,s=15,c=colors[j],alpha=.8)
 axs[0,0].plot([j-.2,j+.2],[np.median(vals)]*2,color=dark,lw=2)
axs[0,0].set(xticks=[0,1],xticklabels=['PHX','HOU'],ylabel='Correction cost (kUSD)',title='(a) Primary 35 °C; valid alternatives')
vc=invalid.correction_class.value_counts().reindex(['Positive correction','Equal-cost alternative','No full-criterion solution'])
axs[0,1].barh(range(3),vc,color=[blue,green,gray]); 
for i,v in enumerate(vc):axs[0,1].text(v+.5,i,str(v),va='center')
axs[0,1].set(yticks=range(3),yticklabels=['Positive','Equal cost','No solution'],xlim=(0,58),xlabel='Invalid mean selections',title='(b) All thresholds'); axs[0,1].invert_yaxis()
models=['energy_half','base','energy_1p5','energy_double']
for j,c in enumerate(cities):
 vals=ec[ec.city==c].set_index('model').loc[models,'median_correction_USD']/1000
 axs[1,0].plot([.5,1,1.5,2],vals,marker='o',c=colors[j],label=c)
axs[1,0].set(xlabel='Battery energy cost multiplier',ylabel='Median correction (kUSD)',title='(c) Reoptimization; pooled thresholds'); axs[1,0].legend(frameon=False)
for j,c in enumerate(cities):
 r=ec[ec.city==c].set_index('model').loc[['base','duration_8h']]; x=np.arange(2)+(j-.5)*.35
 axs[1,1].bar(x,r.warm_selected,width=.34,color=colors[j])
 for xx,v in zip(x,r.warm_selected):axs[1,1].text(xx,v+1,str(v),ha='center',fontsize=8)
axs[1,1].set(xticks=[0,1],xticklabels=['Original','≤8 h'],ylim=(0,72),ylabel='Feasible full-criterion contexts',title='(d) Storage-duration restriction')
save(fig,6)
# all figures are reproducible; export summaries
print('PASS: six figures, 54 invalid selections, 118 transfer rows; frozen replay:',fs.to_dict('records'))

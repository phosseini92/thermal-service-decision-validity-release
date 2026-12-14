"""Rebuild Figure 7 from archived SR2 decisions, no simulation."""
from pathlib import Path
import csv
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter,MaxNLocator
root=Path(__file__).resolve().parents[1]
labels=['historical','new_aligned','new_native']
names=['10-min physics / 10-min grid','5-min physics / 10-min grid','5-min physics / 5-min grid']
colors=['#64748b','#247b88','#b57338']
data=[list(csv.DictReader((root/'evidence/SR2'/f'{l}_corrections.csv').open())) for l in labels]
fig,axes=plt.subplots(1,2,figsize=(10.3,4.1),layout='constrained',gridspec_kw={'width_ratios':[1,1.35]})
x=np.arange(3);w=.24
for i,rows in enumerate(data):
    values=[]
    for th in [32,35,38]:
        a=[r for r in rows if int(r['threshold_C'])==th]
        feasible=[r for r in a if r['mean_policy']]
        assert len(feasible)==5
        values.append(sum(r['mean_thermal_pass']=='False' for r in feasible))
    axes[0].bar(x+(i-1)*w,values,w,label=names[i],color=colors[i])
axes[0].set(xticks=x,xticklabels=['32','35','38'],ylim=(0,5.25),ylabel='Invalid selections (of 5)',xlabel='Prescribed limit (°C)',title='(a) Decision classification')
axes[0].yaxis.set_major_locator(MaxNLocator(integer=True))
cases=[('0.1','grid_restored'),('0.2','grid_restored'),('0.2','extended_island'),('0.6','grid_restored')]
x=np.arange(4)
for i,rows in enumerate(data):
    y=[float(next(r['asset_cost_increment_USD'] for r in rows if r['roof_fraction']==f and r['boundary']==b and r['threshold_C']=='35'))/1000 for f,b in cases]
    axes[1].bar(x+(i-1)*w,y,w,label=names[i],color=colors[i])
axes[1].set(xticks=x,xticklabels=['10% / 30 h','20% / 30 h','20% / 78 h','60% / 30 h'],ylabel='Incremental asset cost (thousand USD)',xlabel='Roof fraction / island duration',title='(b) Correction at 35 °C',ylim=(0,40))
for ax in axes:
    ax.spines[['top','right']].set_visible(False);ax.grid(axis='y',alpha=.22);ax.set_axisbelow(True);ax.tick_params(labelsize=9)
handles,labels=axes[0].get_legend_handles_labels()
fig.legend(handles,labels,loc='outside lower center',ncol=3,frameon=False,fontsize=8)
fig.savefig(root/'figures/Fig7.png',dpi=350,bbox_inches='tight')
fig.savefig(root/'figures/Fig7.pdf',bbox_inches='tight')

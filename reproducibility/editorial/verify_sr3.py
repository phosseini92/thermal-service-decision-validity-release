"""Verify SR.3 numerical claims against preserved CSVs (not a native simulation)."""
import csv,json,math
from pathlib import Path
from collections import Counter
R=Path(__file__).resolve().parents[1]
D=R/'evidence/SR2'
def read(p):return list(csv.DictReader(p.open()))
def require(x,msg):
    if not x:raise AssertionError(msg)
counts={}
for name,expected in [('historical',[4,4,0]),('new_aligned',[0,4,0]),('new_native',[0,4,0])]:
    s=read(D/f'{name}_selections.csv');t=read(D/f'{name}_ties.csv');c=read(D/f'{name}_corrections.csv')
    require(len(s)==72 and len(c)==18,name+' row counts')
    require(sum(r['status']=='FEASIBLE_UNDER_CRITERION' for r in s)==60,name+' feasible count')
    require(max(float(r['max_EENS_kWh']) for r in t)==0,name+' tie EENS')
    v=[]
    for th in ['32','35','38']:
        b=[r for r in c if r['threshold_C']==th];require(len(b)==6,'contexts')
        require(sum(r['mean_policy']!='' for r in b)==5,'denominator')
        v.append(sum(r['mean_thermal_pass']=='False' for r in b))
    require(v==expected,name+' invalid counts')
    q=[r for r in c if r['threshold_C']=='35' and r['mean_thermal_pass']=='False']
    require(len(q)==4 and all(r['valid_tied_mean']=='False' and float(r['asset_cost_increment_USD'])>0 for r in q),name+' correction')
    for r in s:
        if r['threshold_C']!='35' or r['criterion'] not in ('mean_event','warm_event'):continue
        b=next(x for x in s if x['roof_fraction']==r['roof_fraction'] and x['boundary']==r['boundary'] and x['threshold_C']=='35' and x['criterion']==r['criterion'].replace('event','cycle'))
        for key in ('status','policy','asset_cost_USD','BESS_kW','BESS_kWh','roof_E_kWp','roof_N_kWp','roof_S_kWp','roof_W_kWp'):
            require(r[key]==b[key],name+' same representative '+key)
    if name=='new_native':
        require(all(r['warm_policy']=='adaptive6' for r in q),'corrected policy')
        costs=[float(r['asset_cost_increment_USD']) for r in q]
        rel=[float(r['asset_cost_increment_USD'])/float(r['mean_cost'])*100 for r in q]
        de=[float(r['battery_energy_change_kWh']) for r in q]
        require((round(min(costs)),round(max(costs)))==(11441,33568),'native cost range')
        require((round(min(rel),2),round(max(rel),2))==(2.01,14.01),'native relative cost')
        require((min(de),max(de))==(6,26),'native battery change')
    counts[name]={'selections':len(s),'ties':len(t),'corrections':len(c),'invalid_at_32_35_38':v}
fixed=read(D/'R2_H2_inclusive_fixed_replay.csv')
require(len(fixed)==10,'fixed count')
old_bad=[r for r in fixed if r['old_reference_thermal_pass']=='False']
for col in ['aligned_status','native_status']:
    require(Counter(r[col] for r in old_bad)==Counter({'ELECTRICAL_FAIL':5,'THERMAL_FAIL':3}),'fixed invalid class')
require(Counter(r['native_status'] for r in fixed if r['old_reference_thermal_pass']=='True')==Counter({'JOINT_PASS':1,'ELECTRICAL_FAIL':1}),'fixed initially valid')
# Check both native run-status manifests and worst-zone values
runs={}
for st in ['SR1','SR2']:
    status=json.loads((R/'evidence'/st/'suite_status.json').read_text())
    require(status['native_execution']==8 and not status['errors'],st+' run status')
    require(all(x['status']=='PASS_NATIVE_QA' for x in status['runs'].values()),st+' QA')
    runs.update(status['runs'])
require(len(runs)==16,'run total')
for pol,expected in [('adaptive4',35.285),('cap4',35.234),('adaptive6',33.862)]:
    value=max(x['new_native_warm_cycle_C'] for k,x in runs.items() if k.endswith('_'+pol))
    require(round(value,3)==expected,pol+' temp')
print(json.dumps({'status':'PASS','scope':'archived-table verification only','decision_sets':counts,'fixed_replays':len(fixed),'run_status_records':len(runs)},indent=2))

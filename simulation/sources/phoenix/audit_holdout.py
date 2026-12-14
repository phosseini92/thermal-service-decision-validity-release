"""Post-run gates and frozen-design replay; never modifies input design or weather."""
import argparse,csv,json,hashlib,math
from pathlib import Path
from datetime import datetime
import numpy as np,pandas as pd
import qa
from qa import get,series,ZONES,COILS
from adaptive import select,reserved
from decision_core import dispatch
D=Path(__file__).resolve().parent
POL=['control','sham','cap4','cap6','cap8','adaptive4','adaptive6','adaptive8']
FIXED=pd.read_csv(D/'reference/fixed_commands.csv')
SIZING=json.loads((D/'reference/fixed_summary.json').read_text())
GEOM=pd.read_csv(D/'reference/roof_surfaces.csv').set_index('orientation')
KEYS=list('ENSW'); N=4320

def require(c,m):
 if not c:raise RuntimeError(m)
def arr(x,n,k=''):return np.asarray(get(x,n,k),float)
def unique(x,name):
 v=[a for (n,k),a in x.items() if n.lower()==name.lower()];require(len(v)==1,name);return np.asarray(v[0],float)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(path):
 end=(path/'eplusout.end').read_text().lower();require('completed successfully' in end and '0 severe errors' in end,str(path))
 x,h,areas=qa.read_sql(path/'eplusout.sql');s=series(x,areas)
 z=np.array([get(x,'Zone Mean Air Temperature',k) for k in ZONES]);hv=np.array(s['coil'])+np.array(s['fan']);m=np.vstack([z,s['facility'],hv,s['mean'],s['warm']]);sz=[l.strip() for l in (path/'eplusout.eio').read_text().splitlines() if l.strip().startswith('Component Sizing Information,')]
 return x,s,m,sz,areas

def audit_group(root,event,w,a,month,epw,year=2024,extra=True):
 qa.T0=datetime(year,month,1);b=a+180;c=b+288;rep=[];profiles=[];mech=[];solar=[]; commands=[]
 for pol in POL:
  path=root/f'{event}_{w}_{pol}';x,s,m,sz,areas=read(path)
  r=dict(event=event,weather=w,policy=pol,status='PASS',end_summary=(path/'eplusout.end').read_text().strip())
  if pol=='control':
   require(sz==SIZING[w+'_control']['sizing'],f'{event}/{w}: sizing changed from 2023 frozen reference')
   base=m.copy();bsz=sz;bx=x
   temp=np.array([float(v[6]) for v in csv.reader(epw.read_text().splitlines()[8:])]).repeat(6)
   g=np.array([get(x,'Surface Outside Face Incident Solar Radiation Rate per Area',GEOM.loc[k,'surface']) for k in KEYS]).T
   require(g.min()>=-1e-7,'negative roof irradiance');pv=np.clip(.96*g/1000*(1-.004*(temp[:,None]+.03*g-25)),0,1)
   solar=[dict(event=event,weather=w,step=j,**dict(zip(KEYS,pv[a+j]))) for j in range(468)]
  else:
   require(sz==bsz,'sizing mismatch '+str(path));stop=N if pol=='sham' else a
   delta=float(np.max(abs(m[:,:stop]-base[:,:stop])));require(delta<=1e-6,f'{path}: pre-event/sham mismatch {delta}');r['comparison_delta']=delta
   if pol=='sham' or pol.startswith('adaptive'):
    ev=arr(x,'Schedule Value','P6D_Event');require(np.array_equal(ev,np.r_[np.zeros(a),np.ones(180),np.zeros(N-b)]),'event mask')
    flags=np.array([get(x,'Schedule Value',f'P6D_Avail_{i}') for i in range(1,6)]).T
    if pol=='sham':require(np.all(flags==1),'sham commands')
    else:
     used=np.array([unique(x,f'P6D Used Temperature {i}') for i in range(1,6)]).T;lat=np.array([unique(x,f'P6D Latched Temperature {i}') for i in range(1,6)]).T
     lag=float(np.max(abs(used[a:b]-lat[a-1:b-1])));sensor=float(np.max(abs(lat[a-1:b-1]-m[:5,a-1:b-1].T)))
     require(lag<=1e-6 and sensor<=1e-6,f'causal feedback mismatch {lag} {sensor}');require(np.all((used[a:b]>0)&(used[a:b]<80)),'invalid feedback')
     require(np.array_equal(flags[a:b],np.array([select(int(pol[-1]),t) for t in used[a:b]])),'adaptive commands');r.update(lag_max_C=lag,sensor_max_C=sensor)
   else:
    flags=np.array([get(x,'Schedule Value',f'P6_CAP_{i}') for i in range(5)]).T
    expected=FIXED.loc[FIXED.cap_kW==int(pol[-1]),[f'coil{i}' for i in range(1,6)]].to_numpy();require(np.array_equal(flags[a:b],expected),'fixed commands')
   require(np.all(flags[:a]==1) and np.all(flags[b:]==1) and np.all(np.isin(flags,[0,1])),'restoration/nonbinary')
   if pol!='sham':
    cap=int(pol[-1]);peak=float(m[6,a:b].max());require(peak<=cap+.01,f'{path}: cap violation {peak}');off=flags[a:b].T==0
    for n in ['coil_each','gross_each','sensible_each']:require(np.max(abs(np.array(s[n])[:,a:b][off]),initial=0)<=1,'disabled coil output')
    for i,k in enumerate(COILS):require(np.max(abs(arr(x,'Cooling Coil Runtime Fraction',k['name'])[a:b][off[i]]),initial=0)<=1e-6,'disabled runtime')
    r.update(peak_HVAC_kW=peak,cap_kW=cap,max_reserved_W=max(reserved(f) for f in flags[a:b]))
    require(r['max_reserved_W']<=cap*1000,'reservation exceeded')
   for j in range(a,c):commands.append(dict(event=event,weather=w,policy=pol,step=j-a,**{f'coil{i+1}':flags[j,i] for i in range(5)}))
  if pol!='sham':
   for j in range(a,c):
    profiles.append(dict(event=event,weather=w,policy=pol,step=j-a,facility_kW=m[5,j],hvac_kW=m[6,j],mean_C=m[7,j],warm_C=m[8,j],**dict(zip(ZONES,m[:5,j]))))
   if extra:
    for i,z in enumerate(ZONES):
     variables=['Zone Air Relative Humidity','Zone Air System Sensible Cooling Rate','Zone Air System Sensible Heating Rate','Zone Air Heat Balance Internal Convective Heat Gain Rate','Zone Air Heat Balance Surface Convection Rate','Zone Air Heat Balance Outdoor Air Transfer Rate','Zone Air Heat Balance System Air Transfer Rate','Zone People Occupant Count','Zone Mean Radiant Temperature']
     vv={v:arr(x,v,z) for v in variables};q=np.array(s['gross_each'][i]);sens=np.array(s['sensible_each'][i]);p=np.array(s['coil_each'][i]);fan=np.array(s['fan_each'][i])
     for j in range(a-1,c):mech.append(dict(event=event,weather=w,policy=pol,zone=z,step=j-a,temperature_C=m[i,j],coil_total_W=q[j],coil_sensible_W=sens[j],coil_latent_W=q[j]-sens[j],coil_electric_W=p[j],fan_electric_W=fan[j],**{v:vv[v][j] for v in variables}))
  rep.append(r);print(event,w,pol,'PASS',flush=True)
 return rep,profiles,solar,mech,commands

def replay(profiles,solar,out):
 r=pd.read_csv(D/'frozen/A03S_nominal_holdout_designs.csv');v=pd.read_csv(D/'frozen/v041_engineering_reserve_design.csv');v=v[(v.scope=='AB')&(~v.bipv)&(v.status=='FEASIBLE')].copy();v['threshold_C']=35;v['events']='July+August';v['asset_cost_USD']=v.cost_USD
 all_designs=[]
 for i,d in r.iterrows():all_designs.append(('A03S_nominal',i,d,'nominal'))
 for i,d in v.iterrows():all_designs.append(('v041',i,d,d['mode']))
 rows=[];pg={k:g.sort_values('step') for k,g in profiles.groupby(['event','weather','policy'])};sg={k:g.sort_values('step') for k,g in solar.groupby(['event','weather'])}
 for source,i,d,mode in all_designs:
  c=np.array([d[f'roof_{k}_kWp'] for k in KEYS]);require(abs(c.sum()-d.roof_kWp)<1e-8,'PV sum');n=180 if d.boundary=='grid_restored' else 468
  for ev,w in sg:
   g=pg[ev,w,d.policy];pv=np.sum(sg[ev,w][KEYS].to_numpy()*c[None,:],axis=1);load=g.facility_kW.to_numpy();peak=float(g.warm_C.max());
   for condition,pr,br in [('nominal',1.,1.),('combined_stress',.9,.8)]:
    eens=dispatch(load[:n]-pr*pv[:n],float(d.BESS_kW),float(d.BESS_kWh)*br,s0=.9)
    rows.append(dict(source=source,source_row=i,training=d.events,mode=mode,event=ev,weather=w,roof_fraction=d.roof_fraction,boundary=d.boundary,threshold_C=d.threshold_C,policy=d.policy,roof_kWp=d.roof_kWp,BESS_kW=d.BESS_kW,BESS_kWh=d.BESS_kWh,asset_cost_USD=d.asset_cost_USD,condition=condition,EENS_kWh=eens,reference_cycle_peak_C=peak,electrical_pass=eens<=1e-7,thermal_pass=peak<=d.threshold_C,feasible=(eens<=1e-7 and peak<=d.threshold_C)))
 pd.DataFrame(rows).to_csv(out/'frozen_replay.csv',index=False);print('frozen replay rows',len(rows))

def main():
 p=argparse.ArgumentParser();p.add_argument('out',type=Path);args=p.parse_args();out=args.out;manifest=pd.read_csv(D/'run_manifest.csv');reps=[];ps=[];ss=[];ms=[];cs=[]
 for (event,w),g in manifest.groupby(['event','weather'],sort=False):
  row=g.iloc[0];epw=D/row.epw
  for _,q in g.iterrows():require(sha(D/q.idf)==q.idf_sha256 and sha(D/q.epw)==q.epw_sha256,'input hash mismatch')
  a,b,c,d,e=audit_group(out/'runs',event,w,int(row.event_index),int(row.month),epw);reps+=a;ps+=b;ss+=c;ms+=d;cs+=e
  (out/'qa_partial.json').write_text(json.dumps(reps,indent=2)+'\n')
 require(len(reps)==48,'not 48 QA runs');p=pd.DataFrame(ps);s=pd.DataFrame(ss);require(len(p)==42*468 and len(s)==6*468,'profile count');p.to_csv(out/'reference_profiles.csv',index=False);s.to_csv(out/'solar_profiles.csv',index=False);pd.DataFrame(ms).to_csv(out/'mechanism_profiles.csv',index=False);pd.DataFrame(cs).to_csv(out/'commands.csv',index=False);replay(p,s,out)
 (out/'qa_final.json').write_text(json.dumps({'status':'PASS','runs':reps,'profile_rows':len(p),'solar_rows':len(s)},indent=2)+'\n');print('ALL 48 QA PASSED; frozen design replay complete (not field validation)')
if __name__=='__main__':main()

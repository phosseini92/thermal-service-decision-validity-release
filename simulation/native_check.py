"""Bounded repeatability experiment. No new scenarios, no model edits.
Preflight only by default; run six fixed cases with --run. No automatic PASS on absence of engine.
"""
import argparse, csv, hashlib, json, platform, subprocess, sys, traceback, zipfile
from pathlib import Path
from datetime import datetime
import numpy as np
ROOT=Path(__file__).resolve().parent
P=ROOT/'sources/phoenix'; H=ROOT/'sources/houston'
TOL=1e-6 # prospective strict regression tolerance, absolute C or kW, not physical error
CASES=[('Phoenix','H2','A',p,10) for p in ('control','adaptive4')]+[('Houston','H2','A',p,m) for m in (10,5) for p in ('control','adaptive4')]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def require(c,msg):
 if not c:raise RuntimeError(msg)
def read(p):
 with p.open(newline='') as f:return list(csv.DictReader(f))
def case_info(city,event,w,pol,m):
 s=P if city=='Phoenix' else H
 row=next(q for q in read(s/'run_manifest.csv') if (q['event'],q['weather'],q['policy'])==(event,w,pol))
 idf=s/row['idf'];epw=s/row['epw']
 require(sha(idf)==row['idf_sha256'] and sha(epw)==row['epw_sha256'],'original input hash')
 if m==5:
  idf=s/f'models5/{pol}.idf'
  h=next(l.split(maxsplit=1)[0] for l in (s/'SHA256SUMS').read_text().splitlines() if l.split(maxsplit=1)[1].strip().lstrip('*')==f'models5/{pol}.idf')
  require(sha(idf)==h,'five-minute IDF hash')
 return s,row,idf,epw

def compare(actual,ref):
 require(set(actual)==set(ref),'profile keys differ'); d={}
 for k in actual:
  a,b=np.asarray(actual[k]),np.asarray(ref[k]);require(a.shape==b.shape,k+' shape');require(np.isfinite(a).all() and np.isfinite(b).all(),k+' nonfinite')
  d[k]=float(np.max(np.abs(a-b),initial=0))
 return d

def ref_phx(row):
 cols=['CORE_ZN']+[f'PERIMETER_ZN_{i}' for i in range(1,5)]
 q=[x for x in read(ROOT/'sources/Phoenix_reference_profiles.csv') if (x['event'],x['weather'],x['policy'])==(row['event'],row['weather'],row['policy'])];q.sort(key=lambda x:int(x['step']))
 require([int(x['step']) for x in q]==list(range(468)),'Phoenix reference steps')
 return {'zone':np.array([[float(x[c]) for c in cols] for x in q]),**{k:np.array([float(x[c]) for x in q]) for k,c in [('facility','facility_kW'),('hvac','hvac_kW'),('mean','mean_C'),('warm','warm_C')]}}

def audit_worker(city,event,w,pol,m,folder):
 s,row,idf,epw=case_info(city,event,w,pol,m);sys.path.insert(0,str(s))
 if city=='Houston':
  import audit
  actual,sz=audit.audit_native(folder,m,pol,idf);ref=audit.npzload(s/f'prior/{m}/{event}_{w}_{pol}.npz');d=compare(actual,ref)
  old=json.loads((s/f'prior/{m}/{event}_{w}_{pol}_sizes.json').read_text());sizes=audit.compare_sizes({tuple(k):v for k,v in old},audit.sizing_records(folder/'eplusout.sql'))
  require(not sizes,'same-resolution component sizing differs')
 else:
  import audit_holdout as a
  import re
  err=(folder/'eplusout.err').read_text(errors='replace');require(not re.search(r'\*\*\s*(Severe|Fatal)\s*\*\*|Maximum number of iterations|maximum iterations exceeded|iteration limit',err,re.I),'engine diagnostics')
  a.qa.T0=datetime(int(row['year']),int(row['month']),1);x,ss,mm,sizes,areas=a.read(folder);i=int(row['event_index']);j=i+180;c=i+468
  require(sizes==a.SIZING[w+'_control']['sizing'],'Phoenix sizing differs from frozen source')
  actual={'zone':mm[:5,i:c].T,'facility':mm[5,i:c],'hvac':mm[6,i:c],'mean':mm[7,i:c],'warm':mm[8,i:c]};d=compare(actual,ref_phx(row))
  if pol.startswith('adaptive'):
   used=np.array([a.unique(x,f'P6D Used Temperature {k}') for k in range(1,6)]).T;lat=np.array([a.unique(x,f'P6D Latched Temperature {k}') for k in range(1,6)]).T;flags=np.array([a.get(x,'Schedule Value',f'P6D_Avail_{k}') for k in range(1,6)]).T
   require(np.array_equal(a.arr(x,'Schedule Value','P6D_Event'),np.r_[np.zeros(i),np.ones(180),np.zeros(a.N-j)]),'event mask');require(np.max(np.abs(used[i:j]-lat[i-1:j-1]))<=TOL and np.max(np.abs(lat[i-1:j-1]-mm[:5,i-1:j-1].T))<=TOL,'causal feedback');require(np.array_equal(flags[i:j],np.array([a.select(int(pol[-1]),t) for t in used[i:j]])),'adaptive commands');require(np.all(flags[:i]==1) and np.all(flags[j:]==1),'restoration');require(mm[6,i:j].max()<=int(pol[-1])+.01,'cap');off=flags[i:j].T==0
   for k in ['coil_each','gross_each','sensible_each']:require(np.max(np.abs(np.array(ss[k])[:,i:j][off]),initial=0)<=1,'disabled output')
   for k,coil in enumerate(a.COILS):require(np.max(np.abs(a.arr(x,'Cooling Coil Runtime Fraction',coil['name'])[i:j][off[k]]),initial=0)<=1e-6,'disabled runtime')
   require(max(a.reserved(f) for f in flags[i:j])<=int(pol[-1])*1000,'reservation')
  sizes=[]
 status='PASS' if all(v<=(0 if k=='flags' else TOL) for k,v in d.items()) else 'REVIEW_DISCREPANCY'
 (folder/'comparison.json').write_text(json.dumps({'status':status,'case':[city,event,w,pol,m],'max_absolute_delta_by_variable':d,'same_resolution_sizing_differences':len(sizes),'tolerance':TOL},indent=2));return 0 if status=='PASS' else 2

def main():
 p=argparse.ArgumentParser();p.add_argument('--run',action='store_true');p.add_argument('--engine',type=Path,default=Path('/Applications/EnergyPlus-26-1-0/energyplus'));p.add_argument('--out-parent',type=Path,default=Path.home()/'Downloads');p.add_argument('--worker',nargs=6,help=argparse.SUPPRESS);a=p.parse_args()
 if a.worker:
  city,event,w,pol,m,folder=a.worker;return audit_worker(city,event,w,pol,int(m),Path(folder))
 info=[]
 for source in (P,H):
  for line in (source/'SHA256SUMS').read_text().splitlines():
   expected,relative=line.split(maxsplit=1); require(sha(source/relative.strip().lstrip('*'))==expected,'source package hash '+relative)
 require(sha(ROOT/'sources/Phoenix_reference_profiles.csv')=='33a73cfd8930ab3fd4145e9a2946acd4d8d34f53a89d11f194fd2d70332a1ba8','Phoenix reference hash')
 for city,event,w,pol,m in CASES:
  s,row,idf,epw=case_info(city,event,w,pol,m)
  if city=='Phoenix':ref_phx(row)
  else:
   with np.load(s/f'prior/{m}/{event}_{w}_{pol}.npz',allow_pickle=False) as z:require(z['zone'].shape==(4320*(10//m),5),'reference shape')
  info.append({'city':city,'event':event,'weather':w,'policy':pol,'minutes':m,'idf_sha256':sha(idf),'epw_sha256':sha(epw)})
 print(json.dumps(info,indent=2));print('PREFLIGHT PASS: six fixed inputs and reference structures. No engine execution yet.',flush=True)
 if not a.run:return 0
 out=a.out_parent.resolve()/f'Paper6_A64_Native_{datetime.now():%Y%m%d_%H%M%S}';out.mkdir(parents=True,exist_ok=False);status={'status':'INCOMPLETE','environment':{'python':sys.version,'platform':platform.platform(),'numpy':np.__version__},'cases':info,'runs':[]};rc=1
 try:
  version=subprocess.check_output([str(a.engine),'--version'],text=True,stderr=subprocess.STDOUT);status['engine']=version;require('26.1.0-6f2e40d102' in version,'different engine build')
  for city,event,w,pol,m in CASES:
   s,row,idf,epw=case_info(city,event,w,pol,m);folder=out/f'{city}_{event}_{w}_{pol}_{m}min';folder.mkdir();print('RUN',folder.name,flush=True)
   rec={'case':folder.name,'status':'FAIL'}
   try:
    with (folder/'console.log').open('w') as f:q=subprocess.run([str(a.engine),'-w',str(epw),'-d',str(folder),str(idf)],stdout=f,stderr=subprocess.STDOUT)
    require(q.returncode==0,'engine return code '+str(q.returncode))
    with (folder/'audit.log').open('w') as f:q=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--worker',city,event,w,pol,str(m),str(folder)],stdout=f,stderr=subprocess.STDOUT)
    rec['status']='PASS' if q.returncode==0 else 'REVIEW_DISCREPANCY' if q.returncode==2 else 'FAIL';rec['audit_returncode']=q.returncode
   except Exception:rec['error']=traceback.format_exc()
   status['runs'].append(rec);print(rec['status'],folder.name,flush=True)
  if all(r['status']=='PASS' for r in status['runs']) and len(status['runs'])==6:status['status']='PASS_BOUNDED_NATIVE_REPRODUCTION';rc=0
  else:status['status']='REVIEW_REQUIRED'
 except BaseException:status['error']=traceback.format_exc()
 finally:
  (out/'status.json').write_text(json.dumps(status,indent=2));dest=out.with_name(out.name+'_Results.zip');keep={'eplusout.sql','eplusout.err','eplusout.end','eplusout.eio','console.log','audit.log','comparison.json','status.json'}
  with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
   for f in out.rglob('*'):
    if f.is_file() and f.name in keep:z.write(f,Path(out.name)/f.relative_to(out))
  print('RESULT',status['status']);print('UPLOAD',dest)
 return rc
if __name__=='__main__':sys.exit(main())

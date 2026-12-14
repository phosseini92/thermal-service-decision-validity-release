import sys,zipfile,hashlib,json,csv,sqlite3,collections,io
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np,pandas as pd
P=Path('/mnt/data'); A=P/'Paper6_A20R3_20261210_131024_Results.zip'; D=P/'Paper6_v0.4.2A20R3_hardsize'; sys.path.insert(0,str(D));import r3_core as core
from frozen_replay import profile_rows,compare_replay
from run_hardsize import cap_check
W=P/'r3_work'; root='Paper6_A20R3_20261210_131024/'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def task(r):
 name=f"{r['event']}_{r['weather']}_{r['policy']}"; pre=root+'runs/'+r['city']+'/'+name+'/'
 with zipfile.ZipFile(A) as z:
  end=z.read(pre+'eplusout.end').decode(); assert 'completed successfully' in end.lower() and '0 severe errors' in end.lower()
  db=sqlite3.connect(':memory:');db.deserialize(z.read(pre+'eplusout.sql'));x=core.extract(db,int(r['month']));s=core.sizing(db,D/r['idf'],z.read(pre+'eplusout.err').decode(errors='replace'));db.close(); assert json.loads(json.dumps(s))==json.loads(z.read(pre+'r3_sizing.json'))
  assert s['status']=='PASS'; cap=cap_check(x,r);assert cap['status']=='PASS'; eq=None;ps=[];ss=[]
  if r['city']=='Phoenix':
   keys=[tuple(v) for v in json.loads((D/'reference/profile_keys.json').read_text())[name]]
   with np.load(D/'reference/profiles'/f'{name}.npz') as f:eq=core.compare_profiles(x,keys,f['values'])
   assert eq==json.loads(z.read(pre+'r2_equivalence.json')) and eq['status']=='PASS';ps,ss=profile_rows(x,r)
  return dict(city=r['city'],case=name,values=sum(v.size for v in x.values()),max_abs=max((v.get('max_abs',0) for v in eq['variables']),default=0) if eq else None,sizing=s['status'],counts=collections.Counter(f['status'] for f in s['fields']),end=end.strip(),cap=cap),ps,ss
if __name__=='__main__':
 with zipfile.ZipFile(A) as z:
  for l in z.read(root+'SHA256SUMS').decode().splitlines():
   h,n=l.split(maxsplit=1);assert sha(D/n)==h,n
  assert z.read(root+'run_manifest.csv')==(D/'run_manifest.csv').read_bytes()
  rows=list(csv.DictReader((D/'run_manifest.csv').open()));rows=[r for r in rows if r['city']=='Phoenix' or r['policy']=='control'];assert len(rows)==54
  print('manifest verified',flush=True)
 ps=[];ss=[];res=[]
 with ProcessPoolExecutor(max_workers=4) as pool:
  for r,p,s in pool.map(task,rows):
   res.append(r);ps+=p;ss+=s;print(r['city'],r['case'],r['max_abs'],flush=True)
 fr=compare_replay(ps,ss,W);assert fr['status']=='PASS'; print(fr,flush=True)
 with zipfile.ZipFile(A) as z:
  old=pd.read_csv(io.BytesIO(z.read(root+'frozen_replay.csv')));new=pd.read_csv(W/'frozen_replay.csv');pd.testing.assert_frame_equal(old,new,check_exact=False,rtol=1e-12,atol=1e-12)
 (W/'audit.json').write_text(json.dumps({'runs':res,'replay':fr,'source_sha256':sha(A)},indent=2));print('AUDIT PASS',flush=True)

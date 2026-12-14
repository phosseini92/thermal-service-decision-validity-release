import sys,zipfile,csv,shutil
from pathlib import Path
import pandas as pd
P=Path('/mnt/data'); D=P/'Paper6_v0.4.2A21_houston'; R=P/'Paper6_v0.4.2A20R3_hardsize'; W=P/'r3_work/regression'; W.mkdir(exist_ok=True);sys.path.insert(0,str(D));import run_holdout as runner, audit_holdout as audit
A=P/'Paper6_A20R3_20261210_131024_Results.zip'; assert runner.sha(A)==runner.EXPECTED
m=pd.read_csv(R/'run_manifest.csv'); hou=m[(m.city=='Houston')&(m.policy=='control')]; pho=m[(m.city=='Phoenix')&(m.event=='H1')&(m.weather=='A')].copy();pho['idf']=pho.idf.map(lambda v:str(R/v))
with zipfile.ZipFile(A) as z:
 for _,r in pd.concat([hou,pho]).iterrows():
  name=runner.name(r); dest=W/r.city/name;dest.mkdir(parents=True,exist_ok=True);pre=runner.ROOT+'runs/'+r.city+'/'+name+'/'
  for f in ['eplusout.sql','eplusout.err','eplusout.end','eplusout.eio']:(dest/f).write_bytes(z.read(pre+f))
  if r.city=='Houston':runner.check(dest,r)
row=pho.iloc[0]; rep,ps,ss,ms,cs=audit.audit_group(W/'Phoenix','H1','A',int(row.event_index),int(row.month),R/row.epw,manifest=pho)
assert len(rep)==8 and len(ps)==7*468 and len(ss)==468 and len(ms)==7*469*5 and len(cs)==7*468
print('PASS full policy QA regression Phoenix 8/8; six reused Houston controls PASS; diagnostic rows',len(ms),flush=True)

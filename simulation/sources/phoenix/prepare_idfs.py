"""Change only RunPeriod, intervention dates, and add diagnostic outputs."""
import csv,re,hashlib,json
from pathlib import Path
from datetime import datetime
D=Path(__file__).resolve().parent
pols=['control','sham','cap4','cap6','cap8','adaptive4','adaptive6','adaptive8']
extra=['Zone Air Heat Balance Internal Convective Heat Gain Rate','Zone Air Heat Balance Surface Convection Rate','Zone Air Heat Balance Outdoor Air Transfer Rate','Zone People Occupant Count','Zone Mean Radiant Temperature','Site Outdoor Air Dewpoint Temperature']
rows=[]
for ev in csv.DictReader((D/'selected/selected_events.csv').open()):
 t=datetime.fromisoformat(ev['start']); name=ev['regime'].split('_')[0];m=t.month;day=t.day;wd=t.replace(day=1).strftime('%A');a=(day-1)*144+48
 for pol in pols:
  src=D/'source'/f'{pol}.idf';s=src.read_text()
  def period(match):
   orig=match[0]; fields=[x.strip() for x in re.sub(r'!.*','',orig).rstrip(';').split(',')];assert fields[:9]==['RunPeriod','Phoenix August 2023 Weather Ingestion','8','1','2023','8','30','2023','Tuesday'],fields[:9]
   fields[1:9]=[f'Phoenix 2024 {name}',str(m),'1','2024',str(m),'30','2024',wd];return ',\n  '.join(fields)+';'
  s,n=re.subn(r'(?im)^\s*RunPeriod,.*?;',period,s,flags=re.S);assert n==1
  s,n=re.subn(r'Through:\s*8/(15|16|17)\b',lambda q:f'Through: {m}/{day+int(q[1])-16}',s)
  assert n==({'control':0,'sham':3,'cap4':15,'cap6':15,'cap8':15,'adaptive4':3,'adaptive6':3,'adaptive8':3}[pol]),(pol,n)
  s+='\n! A10 diagnostic reporting only\n'+''.join(f'Output:Variable,*,{v},Timestep;\n' for v in extra)
  dst=D/'inputs'/name/f'{pol}.idf';dst.parent.mkdir(exist_ok=True,parents=True);dst.write_text(s)
  for w in 'AB':
   epw=next((D/'weather'/f'{m:02}').glob(f'*_{w}_*.epw'))
   rows.append(dict(event=name,weather=w,policy=pol,year=2024,month=m,start=ev['start'],end=ev['end'],recovery_end=ev['recovery_end'],event_index=a,recovery_index=a+180,cycle_end_index=a+468,idf=str(dst.relative_to(D)),epw=str(epw.relative_to(D)),idf_sha256=hashlib.sha256(dst.read_bytes()).hexdigest(),epw_sha256=hashlib.sha256(epw.read_bytes()).hexdigest()))
with (D/'run_manifest.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
assert len(rows)==48
print('24 IDFs and 48 run combinations prepared')

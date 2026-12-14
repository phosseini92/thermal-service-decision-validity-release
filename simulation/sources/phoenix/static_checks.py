"""Independent checks of frozen sources, prepared calendars and exact scope of IDF edits."""
from pathlib import Path
import csv,hashlib,json,re,datetime
import pandas as pd,numpy as np
D=Path(__file__).resolve().parent
rows=pd.read_csv(D/'run_manifest.csv');assert len(rows)==48 and rows[['event','weather','policy']].drop_duplicates().shape[0]==48
assert rows.idf.nunique()==24 and rows.epw.nunique()==4
assert all(rows.groupby(['event','weather']).size()==8)
for _,r in rows.iterrows():
 t=datetime.datetime.fromisoformat(r.start);end=datetime.datetime.fromisoformat(r.end);rec=datetime.datetime.fromisoformat(r.recovery_end)
 assert (end-t).total_seconds()==30*3600 and (rec-end).total_seconds()==48*3600
 assert r.event_index==(t.day-1)*144+48 and r.cycle_end_index==r.event_index+468<=4320
 assert t-datetime.datetime(2024,t.month,1)>=datetime.timedelta(days=7)
 for kind in ['idf','epw']:assert hashlib.sha256((D/r[kind]).read_bytes()).hexdigest()==r[kind+'_sha256']
 def objects(text):return [tuple(x.strip() for x in o.split(',')) for o in re.sub(r'!.*','',text).split(';') if o.strip()]
 old=objects((D/'source'/f'{r.policy}.idf').read_text());new=objects((D/r.idf).read_text());assert len(new)==len(old)+6
 for o,n in zip(old,new):
  if o[0].lower()=='runperiod':
   assert n[2:9]==(str(t.month),'1','2024',str(t.month),'30','2024',t.replace(day=1).strftime('%A'));assert n[9:]==o[9:]
  elif o[0].lower()=='schedule:compact' and (o[1].startswith('P6_CAP_') or o[1]=='P6D_Event'):
   assert n==tuple(re.sub(r'Through:\s*8/(15|16|17)\b',lambda q:f'Through: {t.month}/{t.day+int(q[1])-16}',x) for x in o)
  else:assert o==n,(r.idf,o[:2],n[:2])
 assert all(o[0].lower()=='output:variable' for o in new[-6:])
for m in [7,8]:
 a,b=[list(csv.reader(next((D/'weather'/f'{m:02}').glob(f'*_{w}_*.epw')).open())) for w in 'AB']
 for x in [a,b]:
  assert len(x)==728 and x[4]==['HOLIDAYS/DAYLIGHT SAVINGS','Yes','0','0','0'] and x[7][4]==datetime.date(2024,m,1).strftime('%A')
  assert [(int(q[0]),int(q[1]),int(q[2]),int(q[3]),int(q[4])) for q in x[8:]]==[(2024,m,i//24+1,i%24+1,60) for i in range(720)]
  for q in x[8:]:
   assert len(q)==35 and float(q[7])<=float(q[6]) and 0<=float(q[8])<=100.01 and 90000<=float(q[9])<=105000 and 0<=float(q[21]);assert 0<=float(q[15])<=float(q[13]) and float(q[14])>=0
 assert all(x[13:16]==y[13:16] for x,y in zip(a[8:],b[8:]))
print('PASS: all 48 run hashes, 24 IDFs, exact non-calendar object preservation, four EPW calendars and solar parity')

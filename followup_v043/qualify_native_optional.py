"""Optional native-SQL extraction: supply the original archive, not distributed."""
from pathlib import Path
import sys,zipfile,sqlite3,tempfile
import pandas as pd,numpy as np
if len(sys.argv)!=3:raise SystemExit('usage: python qualify_native_optional.py ARCHIVE.zip OUTPUT_DIRECTORY')
ROOT=Path(__file__).resolve().parent;out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
# Physical variables extracted from six archived native simulations; hourly operative and same-frequency dry bulb; exclude attic.
archive=Path(sys.argv[1]); rows=[]
with zipfile.ZipFile(archive) as z:
 for name in z.namelist():
  if not name.endswith('.sql'):continue
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'eplusout.sql';path.write_bytes(z.read(name)); con=sqlite3.connect(path)
   assert con.execute('pragma integrity_check').fetchone()[0]=='ok'
   q=pd.read_sql_query("""select d.KeyValue zone,d.Name variable,d.ReportingFrequency frequency,d.Units units,t.Month,t.Day,t.Hour,t.Minute,t.Interval,r.Value value from ReportData r join ReportDataDictionary d using(ReportDataDictionaryIndex) join Time t using(TimeIndex) where d.KeyValue in ('CORE_ZN','PERIMETER_ZN_1','PERIMETER_ZN_2','PERIMETER_ZN_3','PERIMETER_ZN_4') and d.Name in ('Zone Operative Temperature','Zone Air Relative Humidity','Zone Mean Radiant Temperature','Zone Mean Air Temperature') and t.WarmupFlag=0 and t.Month=8 and t.Day between 20 and 23""",con);con.close()
   q['end']=pd.to_datetime(dict(year=2024,month=q.Month,day=q.Day))+pd.to_timedelta(q.Hour*60+q.Minute,unit='m')
   # EnergyPlus hourly Hour field is endpoint hour (Minute=0 for hourly); validate counts rather than assume.
   for phase,end in [('event','2024-08-21 14:00'),('cycle','2024-08-23 14:00')]:
    a=q[(q.end>pd.Timestamp('2024-08-20 08:00'))&(q.end<=pd.Timestamp(end))]
    for (v,f,u),g in a.groupby(['variable','frequency','units']):
     interval=60 if f=='Hourly' else int(g.Interval.iloc[0]);expected=(30 if phase=='event' else 78)*60//interval*5
     rows.append(dict(case=name.split('/')[-2],phase=phase,variable=v,frequency=f,units=u,n=len(g),expected=expected,complete=len(g)==expected and g.zone.nunique()==5 and not g.duplicated(['zone','end']).any() and np.isfinite(g.value).all(),min=g.value.min(),max=g.value.max(),mean=g.value.mean()))
f=pd.DataFrame(rows);f.to_csv(out/'physical_SQL_metrics.csv',index=False);print('physical groups',len(f),'complete',f.complete.sum());print(f[(f.phase=='cycle')&(f.frequency=='Hourly')].pivot(index='case',columns='variable',values='max').to_string())

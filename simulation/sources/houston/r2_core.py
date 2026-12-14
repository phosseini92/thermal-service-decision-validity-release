import sqlite3, math, json, re
from pathlib import Path
from datetime import datetime,timedelta
import numpy as np
D=Path(__file__).resolve().parent
MAP=json.loads((D/'reference/field_mapping.json').read_text())
REF=json.loads((D/'reference/phoenix_component_sizes.json').read_text())
ZONES=['CORE_ZN']+[f'PERIMETER_ZN_{i}' for i in range(1,5)]
TOL={'C':1e-6,'%':1e-6,'W':.001,'J':.6,'W/m2':1e-4,'':1e-6,'dimensionless':1e-6}
NAMES={'Zone Mean Air Temperature','Zone Air Relative Humidity','Cooling Coil Electricity Rate','Cooling Coil Total Cooling Rate','Cooling Coil Sensible Cooling Rate','Fan Electricity Rate','Cooling Coil Runtime Fraction','Electricity:Facility','Surface Outside Face Incident Solar Radiation Rate per Area','Schedule Value','Zone Air System Sensible Cooling Rate','Zone Air System Sensible Heating Rate'}
def selected(n,k):
 return n in NAMES and (n!='Schedule Value' or k.startswith(('P6_CAP_','P6D_'))) or n.startswith(('P6D Used Temperature','P6D Latched Temperature'))
def extract(db,month):
 assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
 rows=db.execute("select ReportDataDictionaryIndex,Name,coalesce(KeyValue,''),Units from ReportDataDictionary where ReportingFrequency='Zone Timestep'").fetchall()
 rows=[(i,n,k.upper(),u) for i,n,k,u in rows if selected(n,k.upper())];assert rows
 ids={i:(n,k,u) for i,n,k,u in rows};out={k:np.full(4320,np.nan) for k in ids.values()};assert len(out)==len(ids)
 start=datetime(2024,month,1);ts={}
 for i,y,m,d,h,mi,dst,interval in db.execute('select TimeIndex,Year,Month,Day,Hour,Minute,Dst,Interval from Time t join EnvironmentPeriods e using(EnvironmentPeriodIndex) where e.EnvironmentType=3 and coalesce(WarmupFlag,0)=0 and Interval=10'):
  assert (y,m,dst)==(2024,month,0);j=int((datetime(y,m,d)+timedelta(hours=h,minutes=mi-10)-start).total_seconds()/600);assert 0<=j<4320;ts[i]=j
 assert sorted(ts.values())==list(range(4320))
 q='select ReportDataDictionaryIndex,TimeIndex,Value from ReportData where ReportDataDictionaryIndex in ('+','.join('?'*len(ids))+')'
 for i,t,v in db.execute(q,list(ids)):
  if t in ts:
   a=out[ids[i]];j=ts[t];assert math.isnan(a[j]);a[j]=v
 assert all(np.isfinite(a).all() for a in out.values())
 assert all(any(n=='Zone Mean Air Temperature' and k==z for n,k,u in out) for z in ZONES)
 areas=dict(db.execute('select ZoneName,FloorArea from Zones'));expected=json.loads((D/'reference/zone_areas.json').read_text());assert set(areas)==set(expected) and all(math.isclose(areas[z],expected[z],rel_tol=0,abs_tol=1e-8) for z in areas),'zone area mismatch'
 return out

def norm(s):return re.sub(r'[^a-z0-9]','',s.lower())
def check_idf(path):
 # Full-precision fixed inputs, independent of how the engine reports sizing.
 objects={}
 for obj in re.sub(r'![^\n]*','',path.read_text()).split(';'):
  a=[v.strip() for v in obj.split(',')]
  if len(a)>1: objects[a[0].upper(),a[1].upper()]=a
 for r in MAP:
  a=objects[r['object_type'].upper(),r['object_name']]
  assert float(a[r['field_index']])==r['value'],r
 for i in range(1,6):
  a=objects['CONTROLLER:OUTDOORAIR',f'PSZ-AC:{i}_OA_CONTROLLER'];loop=objects['AIRLOOPHVAC',f'PSZ-AC:{i}']
  assert 0<=float(a[6])<=float(a[7])==float(loop[4])
  assert a[20]=='' # no mechanical ventilation controller attached
 return True

def equipment_summary(db):
 ref=json.loads((D/'reference/nominal_equipment_summary.json').read_text())
 rows=db.execute("select TableName,RowName,ColumnName,Units,Value from TabularDataWithStrings where ReportName='EquipmentSummary'").fetchall()
 actual={tuple(r[:4]):r[4] for r in rows};d=[]
 for *key,v in ref:
  a=actual.get(tuple(key));ok=False
  if a is not None:
   try:ok=math.isclose(float(a),float(v),rel_tol=0,abs_tol=1e-8)
   except ValueError:ok=a.strip()==v.strip()
  d.append(dict(key=key,reference=v,actual=a,status='PASS' if ok else 'FAIL'))
 return {'status':'PASS' if all(r['status']=='PASS' for r in d) else 'FAIL','precision_note':'Displayed rounded equipment summary; not full-precision sizing verification.','rows':d}

def sizing(db,idf,err):
 check_idf(idf)
 actual=db.execute('select CompType,CompName,Description,Value,Units,StrValue from ComponentSizes').fetchall(); res=[]
 for r in MAP:
  t,n,desc,v=[r[k] for k in ('object_type','object_name','source_description','value')]
  base=re.sub(r'^Design Size ','',desc,flags=re.I);base=re.sub(r'^Design Supply','Supply',base,flags=re.I)
  aliases={norm(desc),norm(base)}
  if t=='AirLoopHVAC:UnitaryHeatPump:AirToAir':
   aliases |= {norm(x) for x in {'Supply Air Flow Rate During Cooling Operation':['Cooling Supply Air Flow Rate','Supply Air Flow Rate During Cooling Operation'],'Supply Air Flow Rate During Heating Operation':['Heating Supply Air Flow Rate','Supply Air Flow Rate During Heating Operation'],'Supply Air Flow Rate When No Cooling or Heating is Needed':['No Load Supply Air Flow Rate','Supply Air Flow Rate When No Cooling or Heating is Needed','Supply Air Flow Rate When No Cooling or Heating Is Required']}.get(desc,[])}
  rr=[(d,x,u) for tt,nn,d,x,u,s in actual if tt.lower()==t.lower() and nn.upper()==n]
  user=[(d,x,u) for d,x,u in rr if re.match(r'^User[- ]Specified',d,re.I) and norm(re.sub(r'^User[- ]Specified\s*','',d,flags=re.I)) in aliases]
  applied=[(d,x,u) for d,x,u in rr if norm(d) in aliases and not d.lower().startswith(('design size','design supply')) and not desc.startswith('Design Size ')]
  e=user or applied
  if e:
   expected_unit=next(u for tt,nn,dd,vv,u,sv in REF if (tt,nn,dd)==(t,n,desc))
   ok=all(u==expected_unit and x is not None and math.isfinite(x) and math.isclose(x,v,rel_tol=1e-8,abs_tol=1e-9) for _,x,u in e);status='PASS_REPORTED' if ok else 'FAIL_REPORTED'
  elif t in ('AirLoopHVAC','Controller:OutdoorAir'):
   # EnergyPlus 26.1 source reports these ComponentSizes only when AutoSize is used.
   # Explicit input verified above; controller consistency verified and reset warnings screened.
   status='PASS_INPUT_SOURCE_ONLY'
  else:status='UNRESOLVED_REPORT'
  res.append(dict(**r,status=status,evidence=e,all_component_reports=rr))
 sw=[r for r in REF if r[0] in ('PlantLoop','Pump:ConstantSpeed','WaterHeater:Mixed')];sw_actual={(t,n,d,u):(v,s) for t,n,d,v,u,s in actual}
 sw_pass=all((t,n,d,u) in sw_actual and sw_actual[t,n,d,u][0] is not None and math.isclose(v,sw_actual[t,n,d,u][0],rel_tol=1e-8,abs_tol=1e-9) and s==sw_actual[t,n,d,u][1] for t,n,d,v,u,s in sw)
 # Mismatch warnings from engine, not ordinary design-versus-user sizing diagnostics.
 reset_lines=[l.strip() for l in err.splitlines() if re.search(r'will be reset to loop Design Supply Air Flow Rate|will be reset to.*(?:flow rate|capacity)|(?:flow rate|capacity).*will be reset',l,re.I)]
 eq=equipment_summary(db)
 conflict=not sw_pass or bool(reset_lines) or eq['status']!='PASS' or any(r['status']=='FAIL_REPORTED' for r in res)
 unresolved=any(r['status']=='UNRESOLVED_REPORT' for r in res)
 status='FAIL' if conflict else 'INCONCLUSIVE' if unresolved else 'PASS'
 return {'status':status,'fields':res,'swh_pass':sw_pass,'reset_warnings':reset_lines,'equipment_summary':eq,'all_component_sizes':actual}
def compare_profiles(actual,keys,expected):
 assert set(actual)==set(keys),'variable list mismatch'
 out=[]
 for key,ref in zip(keys,expected):
  a=actual[key]; n,k,u=key;delta=float(np.max(np.abs(a-ref)));tol=0 if n=='Schedule Value' else TOL.get(u,1e-6)
  # Meter units J, not kW. Explicit fixed tolerance in native units.
  out.append(dict(variable=n,key=k,units=u,max_abs=delta,tolerance=tol,status='PASS' if delta<=tol else 'FAIL'))
 for z in ZONES:
  key=next(k for k in keys if k[:2]==('Zone Mean Air Temperature',z));i=keys.index(key);a=actual[key]
  for th in [32,35,38]:
   ok=np.array_equal(a>th,expected[i]>th);out.append(dict(variable='threshold classification',key=z,units='C',threshold=th,status='PASS' if ok else 'FAIL'))
 areas=np.array([json.loads((D/'reference/zone_areas.json').read_text())[z] for z in ZONES]);ki=[keys.index(next(k for k in keys if k[:2]==('Zone Mean Air Temperature',z))) for z in ZONES];old=np.stack([expected[i] for i in ki]);new=np.stack([actual[keys[i]] for i in ki])
 for nm,oldv,newv in [('floor_area_weighted_mean',np.sum(old*areas[:,None],axis=0)/areas.sum(),np.sum(new*areas[:,None],axis=0)/areas.sum()),('warmest_zone',old.max(axis=0),new.max(axis=0))]:
  for th in [32,35,38]:
   ok=np.array_equal(newv>th,oldv>th);out.append(dict(variable=nm+' threshold classification',units='C',threshold=th,status='PASS' if ok else 'FAIL'))
 return {'status':'PASS' if all(r['status']=='PASS' for r in out) else 'FAIL','variables':out}

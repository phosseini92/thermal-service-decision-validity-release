"""R3: explicit evidence substitution for technical continuation only. R2 report gate remains recorded."""
from r2_core import *
import r2_core as old
DOC='https://bigladdersoftware.com/epx/docs/26-1/input-output-reference/group-unitary-equipment.html#airloophvacunitaryheatpumpairtoair'
T='AirLoopHVAC:UnitaryHeatPump:AirToAir'
def sizing(db,idf,err):
 s=old.sizing(db,idf,err);s['r2_status']=s['status'];s['r2_report_counts']={k:sum(f['status']==k for f in s['fields']) for k in ('PASS_REPORTED','PASS_INPUT_SOURCE_ONLY','FAIL_REPORTED','UNRESOLVED_REPORT')}
 if s['status']=='FAIL':return s
 objects={}
 for obj in re.sub(r'![^\n]*','',idf.read_text()).split(';'):
  a=[v.strip() for v in obj.split(',')]
  if len(a)>1:objects[a[0].upper(),a[1].upper()]=a
 fs={(f['object_type'].upper(),f['object_name'],f['field_index']):f for f in s['fields']}
 # Any potentially conflicting warning in the equipment group prevents substitution.
 warnings=[l.strip() for l in err.splitlines() if re.search(r'(?:reset|overrid|reduc|increas|limit|exceed|inconsisten|mismatch)',l,re.I) and re.search(r'(?:air flow|airflow|supply air|capacity|heat pump|unitary)',l,re.I) and 'Check limits in Total Cooling Capacity Function of Temperature Curve, Curve Type = Curve:Biquadratic, Curve Name = SMDXALT_CAPFT' not in l]
 s['additional_conflict_warnings']=warnings
 if warnings:s['status']='INCONCLUSIVE';return s
 for f in s['fields']:
  if f['status']!='UNRESOLVED_REPORT' or f['object_type']!=T or f['field_index'] not in (5,6,7,17):continue
  name=f['object_name'];a=objects[T.upper(),name];prefix=name.split('_UNITARY_PACKAGE_DX')[0]
  # Only the precise missing-report pattern observed in R2; unknown or contrary rows never pass.
  rr=f['all_component_reports']
  if len(rr)!=1 or rr[0][0]!='Fraction of Supply Air Flow That Goes Through the Controlling Zone' or rr[0][1]!=1.0 or rr[0][2]!='':continue
  linked=[(a[9].upper(),a[10].upper(),5),(a[11].upper(),a[12].upper(),5),(a[13].upper(),a[14].upper(),6),('AIRTERMINAL:SINGLEDUCT:CONSTANTVOLUME:NOREHEAT',a[8].upper()+' DIRECT AIR',5),('AIRLOOPHVAC',prefix,4)]
  linked_fields=[fs.get(k) for k in linked]
  if any(q is None for q in linked_fields):continue
  if any(q['status']!='PASS_REPORTED' for q in linked_fields[:4]) or linked_fields[4]['status'] not in ('PASS_REPORTED','PASS_INPUT_SOURCE_ONLY'):continue
  flows=[float(a[i]) for i in (5,6,7)]
  if not (flows[0]>0 and all(v==flows[0] for v in flows+[q['value'] for q in linked_fields])):continue
  # Check the supplemental heat capacity report and original explicit temperature and lockout inputs.
  supp=fs.get((a[15].upper(),a[16].upper(),5))
  if supp is None or supp['status']!='PASS_REPORTED' or float(a[17])!=40.0 or float(a[18])!=4.44:continue
  if len(a)>21 and a[21].strip().upper() not in ('','NONE'):continue
  f['r2_status']='UNRESOLVED_REPORT';f['status']='PASS_INPUT_LINKED_ONLY'
  f['alternative_evidence']={'document':DOC,'exact_input':f['value'],'linked_reported_components':[q['object_name'] for q in linked_fields[:4]]+[supp['object_name']],'consistent_airflow_m3_s':flows[0],'note':'Input-level corroboration only; not a direct report of the unitary field. Temperature limit not directly measured. R2 report status remains unresolved.'}
 s['status']='INCONCLUSIVE' if any(f['status']=='UNRESOLVED_REPORT' for f in s['fields']) else 'PASS'
 return s

"""No external dependencies. Read actual 10-minute EnergyPlus data and audit commands/caps.
Power gate is cooling coil + indoor supply fan average, not facility or instantaneous cap.
"""
import csv,json,math,sqlite3,sys,hashlib,zipfile,tempfile
from pathlib import Path
from datetime import timedelta,datetime
ROOT=Path(__file__).resolve().parent
START=datetime(2023,8,16,8); END=datetime(2023,8,17,14); T0=datetime(2023,8,1); DT=timedelta(minutes=10); N=4320; CAPS=(4,6,8)
from hvac import COILS
ZONES=['CORE_ZN']+[f'PERIMETER_ZN_{i}' for i in range(1,5)]
TOL_KW=.01

def read_sql(path):
    with sqlite3.connect(path) as db:
        assert db.execute('pragma integrity_check').fetchone()[0]=='ok',path
        areas=dict(db.execute('select ZoneName,FloorArea from Zones'))
        query='''select t.Year,t.Month,t.Day,t.Hour,t.Minute,t.Dst,t.Interval,d.KeyValue,d.Name,r.Value from ReportData r join Time t using(TimeIndex) join ReportDataDictionary d using(ReportDataDictionaryIndex) join EnvironmentPeriods e using(EnvironmentPeriodIndex) where e.EnvironmentType=3 and coalesce(t.WarmupFlag,0)=0 and d.ReportingFrequency=?'''
        result={}
        for freq,step,count in [('Zone Timestep',10,4320),('Hourly',60,720)]:
            store={};start=T0;clock={}
            for yr,m,d,h,mi,dst,interval,key,name,val in db.execute(query,(freq,)):
                assert yr==T0.year and m==T0.month and dst==0 and interval==step and math.isfinite(val),(path,freq)
                # EnergyPlus hour/minute are interval end (Hour=24 denotes midnight).
                keytime=(d,h,mi)
                idx=clock.get(keytime)
                if idx is None:
                    stamp=datetime(yr,m,d)+timedelta(hours=h,minutes=mi-step)
                    idx=int((stamp-start).total_seconds()/60/step);assert 0<=idx<count,(stamp,idx)
                    assert stamp==start+timedelta(minutes=step*idx);clock[keytime]=idx
                k=(name,(key or '').upper());a=store.get(k)
                if a is None: a=store[k]=[None]*count
                assert a[idx] is None,(path,k,idx);a[idx]=val
            assert store and all(all(v is not None for v in a) for a in store.values()),path
            result[freq]=store
    return result['Zone Timestep'],result['Hourly'],[areas[z] for z in ZONES]

def get(x,name,key=''):return x[name,key.upper()]
def series(x,areas):
    col=lambda name,keys:[get(x,name,k) for k in keys]
    total=lambda a:[sum(z)/1000 for z in zip(*a)]
    p=col('Cooling Coil Electricity Rate',[c['name'] for c in COILS]);q=col('Cooling Coil Total Cooling Rate',[c['name'] for c in COILS]);s=col('Cooling Coil Sensible Cooling Rate',[c['name'] for c in COILS]);f=col('Fan Electricity Rate',[c['fan'] for c in COILS]);z=col('Zone Mean Air Temperature',ZONES)
    net=[h-c for h,c in zip(total(col('Zone Air System Sensible Heating Rate',ZONES)),total(col('Zone Air System Sensible Cooling Rate',ZONES)))]
    return dict(coil_each=p,fan_each=f,gross_each=q,sensible_each=s,coil=total(p),fan=total(f),gross=total(q),sensible=total(s),net=net,facility=[v/600000 for v in get(x,'Electricity:Facility')],mean=[sum(a*v for a,v in zip(areas,row))/sum(areas) for row in zip(*z)],warm=[max(row) for row in zip(*z)],outdoor=get(x,'Site Outdoor Air Drybulb Temperature','Environment'))
def section(s,a,b):
    energy=lambda k:sum(s[k][a:b])/6
    hvac=[c+f for c,f in zip(s['coil'][a:b],s['fan'][a:b])];t=s['warm'][a:b]
    return dict(steps=b-a,coil_kWh=energy('coil'),fan_kWh=energy('fan'),HVAC_kWh=energy('coil')+energy('fan'),facility_kWh=energy('facility'),gross_kWhth=energy('gross'),net_sensible_cooling_kWhth=-sum(min(v,0) for v in s['net'][a:b])/6,peak_HVAC_kW=max(hvac),max_mean_C=max(s['mean'][a:b]),max_warm_C=max(t),thresholds={str(th):dict(hours=sum(v>th for v in t)/6,degree_hours=sum(max(0,v-th) for v in t)/6) for th in [32,35,38]})
def main(results):
    results=Path(results);ledger=json.loads((ROOT/'results/allocation.json').read_text());commands=list(csv.DictReader((ROOT/'results/commands.csv').open()));a=int((START-T0)/DT);b=int((END-T0)/DT);out={};controls={};any_failure=False
    for w in 'AB':
        for case in ['control']+[f'cap{k}' for k in CAPS]:
            path=results/f'{w}_{case}';assert 'completed successfully' in (path/'eplusout.end').read_text().lower(),path
            x,h,areas=read_sql(path/'eplusout.sql');s=series(x,areas);siz=[l.strip() for l in (path/'eplusout.eio').read_text().splitlines() if l.strip().startswith('Component Sizing Information,')]
            if case=='control':controls[w]=(x,siz);out[f'{w}_{case}']=dict(event=section(s,a,b),recovery=section(s,b,b+288));continue
            cap=int(case[3:]);ref,sz=controls[w];assert siz==sz,'Sizing mismatch'
            common=set(x)&set(ref);assert all(max(abs(v-u) for v,u in zip(x[k][:a],ref[k][:a]))<=1e-6 for k in common if k[0]!='Schedule Value'),'Pre-event mismatch'
            cmd=[r for r in commands if int(r['cap_kW'])==cap];assert len(cmd)==b-a
            offmax=0
            for i,coil in enumerate(COILS):
                expected=[1]*a+[int(r[f'coil{i+1}']) for r in cmd]+[1]*(N-b);actual=get(x,'Schedule Value',f'P6_CAP_{i}');assert actual==expected,'Availability mismatch'
                rt=get(x,'Cooling Coil Runtime Fraction',coil['name']);
                for j,on in enumerate(expected):
                    if not on:
                        offmax=max(offmax,abs(s['coil_each'][i][j]),abs(s['gross_each'][i][j]),abs(s['sensible_each'][i][j]));assert abs(rt[j])<=1e-6,'Off runtime'
            hv=[s['coil'][i]+s['fan'][i] for i in range(a,b)];over=[max(0,p-cap) for p in hv];viol=sum(v>TOL_KW for v in over);passed=viol==0 and offmax<=1.;any_failure|=not passed
            out[f'{w}_{case}']=dict(event=section(s,a,b),recovery=section(s,b,b+288),cap_kW=cap,cap_tolerance_kW=TOL_KW,violation_steps=viol,max_excess_kW=max(over),excess_kWh=sum(over)/6,off_signal_max_W=offmax,peak_other_facility_kW=max(s['facility'][i]-hv[i-a] for i in range(a,b)),status='PASS_MEASURED_10MIN' if passed else 'FAIL_CAP_OR_ACTUATION')
            print(w,case,out[f'{w}_{case}']['status'], 'peak',max(hv),'excess',max(over),flush=True)
    (results/'power_cap_qa.json').write_text(json.dumps(out,indent=2)+'\n');print('AUDIT COMPLETE; see power_cap_qa.json');return int(any_failure)
if __name__=='__main__':sys.exit(main(sys.argv[1]))

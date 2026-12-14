"""Raw-SQL audit; preserve SR1 gates, no convergence claim."""
import csv,json,sqlite3,math,re,hashlib
from pathlib import Path
from datetime import datetime,timedelta
from contextlib import closing
import numpy as np
from qa import ZONES,COILS
from adaptive import select,reserved
import r3_core
from build_models import D,require,POL
A=2784; B=A+180; C=B+288; N=4320
def read_csv(p):
    with p.open(newline='') as f:return list(csv.DictReader(f))
def write_csv(p,rows):
    require(bool(rows),'empty table')
    with p.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1<<20),b''):h.update(chunk)
    return h.hexdigest()
def delta(x,y):return float(np.max(np.abs(x-y)))
def extract(path,minutes,policy):
    f=10//minutes;n=N*f;start=datetime(2024,8,1)
    wanted={'Zone Mean Air Temperature','Cooling Coil Electricity Rate','Cooling Coil Total Cooling Rate','Cooling Coil Sensible Cooling Rate','Fan Electricity Rate','Cooling Coil Runtime Fraction','Electricity:Facility','Surface Outside Face Incident Solar Radiation Rate per Area'}
    with closing(sqlite3.connect(path)) as c:
        require(c.execute('pragma quick_check').fetchone()[0]=='ok','SQL quick_check')
        ts={}
        for i,y,m,d,h,mi,dst,iv in c.execute('select TimeIndex,Year,Month,Day,Hour,Minute,Dst,Interval from Time join EnvironmentPeriods using(EnvironmentPeriodIndex) where EnvironmentType=3 and coalesce(WarmupFlag,0)=0 and Interval=?',(minutes,)):
            require((y,m,dst)==(2024,8,0),'unexpected clock')
            stamp=datetime(y,m,d)+timedelta(hours=h,minutes=mi-minutes)
            q=(stamp-start).total_seconds()/(60*minutes)
            require(q==int(q) and 0<=q<n,'clock outside range')
            ts[i]=int(q)
        require(sorted(ts.values())==list(range(n)),'incomplete/duplicate calendar')
        ids={}
        for i,name,key,u in c.execute("select ReportDataDictionaryIndex,Name,coalesce(KeyValue,''),Units from ReportDataDictionary where ReportingFrequency='Zone Timestep'"):
            k=key.upper()
            if name in wanted or (name=='Schedule Value' and k.startswith(('P6_CAP_','P6D_'))) or name.startswith(('P6D Used Temperature','P6D Latched Temperature')):
                ids[i]=(name,k,u)
        require(len(set(ids.values()))==len(ids),'duplicate dictionary')
        v={k:np.full(n,np.nan) for k in ids.values()}
        q='select ReportDataDictionaryIndex,TimeIndex,Value from ReportData where ReportDataDictionaryIndex in ('+','.join('?'*len(ids))+')'
        for i,t,x in c.execute(q,list(ids)):
            if t in ts:
                a=v[ids[i]];j=ts[t];require(np.isnan(a[j]) and math.isfinite(x),'duplicate or nonfinite data');a[j]=x
        require(all(np.isfinite(x).all() for x in v.values()),'incomplete series')
        areas=dict(c.execute('select ZoneName,FloorArea from Zones'))
        old=json.loads((D/'reference/zone_areas.json').read_text())
        require(set(areas)==set(old) and all(abs(areas[z]-old[z])<=1e-8 for z in old),'zone areas')
    def get(name,key=None,unit=None):
        a=[x for (nm,k,u),x in v.items() if nm==name and (key is None or k==key.upper()) and (unit is None or u==unit)]
        require(len(a)==1,f'expected unique series {name}/{key}/{unit}, got {len(a)}')
        return a[0]
    zone=np.stack([get('Zone Mean Air Temperature',z,'C') for z in ZONES],axis=1)
    facility=get('Electricity:Facility',unit='J')/(minutes*60000)
    coil=np.stack([get('Cooling Coil Electricity Rate',c['name'],'W') for c in COILS],axis=1)
    fan=np.stack([get('Fan Electricity Rate',c['fan'],'W') for c in COILS],axis=1)
    gross=np.stack([get('Cooling Coil Total Cooling Rate',c['name'],'W') for c in COILS],axis=1)
    sens=np.stack([get('Cooling Coil Sensible Cooling Rate',c['name'],'W') for c in COILS],axis=1)
    rt=np.stack([get('Cooling Coil Runtime Fraction',c['name']) for c in COILS],axis=1)
    hvac=(coil+fan).sum(axis=1)/1000
    mean=zone@np.array([areas[z] for z in ZONES])/sum(areas[z] for z in ZONES)
    geom={r['orientation']:r['surface'] for r in read_csv(D/'reference/roof_surfaces.csv')}
    irr=np.stack([get('Surface Outside Face Incident Solar Radiation Rate per Area',geom[k],'W/m2') for k in 'ENSW'],axis=1) if policy=='control' else np.empty((n,0))
    ret=dict(zone=zone,facility=facility,hvac=hvac,mean=mean,warm=zone.max(axis=1),irr=irr)
    require(facility.min()>=-1e-8 and hvac.min()>=-1e-8 and np.max(hvac-facility)<=1e-6,'facility/HVAC accounting')
    if policy!='control':
        a,b=A*f,B*f;cap=int(policy[-1]) if policy!='sham' else 0
        if policy.startswith('cap'):
            flags=np.stack([get('Schedule Value',f'P6_CAP_{j}') for j in range(5)],axis=1)
            expected=np.array([[int(r[f'coil{i}']) for i in range(1,6)] for r in read_csv(D/'reference/fixed_commands.csv') if r['cap_kW']==str(cap)])
            require(expected.shape==(180,5) and np.array_equal(flags[a:b],np.repeat(expected,f,axis=0)),'fixed mask')
        else:
            flags=np.stack([get('Schedule Value',f'P6D_Avail_{i}') for i in range(1,6)],axis=1)
            ev=get('Schedule Value','P6D_Event')
            require(np.array_equal(ev,np.r_[np.zeros(a),np.ones(180*f),np.zeros(n-b)]),'event mask')
            if policy=='sham':
                require(np.all(flags==1),'sham mask')
            else:
                used=np.stack([get(f'P6D Used Temperature {i}') for i in range(1,6)],axis=1)
                lat=np.stack([get(f'P6D Latched Temperature {i}') for i in range(1,6)],axis=1)
                prior=zone[a-f:b-f].reshape(-1,f,5).mean(axis=1)
                require(delta(lat[a-1:b-1:f],prior)<=1e-6,'latch is not completed block mean')
                require(delta(used[a:b],np.repeat(prior,f,axis=0))<=1e-6,'causal used temperature')
                require(np.array_equal(flags[a:b],np.repeat(np.array([select(cap,t) for t in prior]),f,axis=0)),'adaptive mask/cadence')
        require(np.all(np.isin(flags,[0,1])) and np.all(flags[:a]==1) and np.all(flags[b:]==1),'availability boundary')
        if policy!='sham':
            off=flags[a:b]==0
            require(all(np.max(np.abs(k[a:b][off]),initial=0)<=1 for k in (coil,gross,sens)),'disabled output')
            require(np.max(np.abs(rt[a:b][off]),initial=0)<=1e-6,'disabled runtime')
            require(max(reserved(x) for x in flags[a:b])<=cap*1000,'reservation')
            require(hvac[a:b].reshape(-1,f).mean(axis=1).max()<=cap+.01,'original 10-min HVAC cap')
            ret['native_cap_peak_kW']=np.asarray(float(hvac[a:b].max()))
        ret['flags']=flags
    return ret
def pv(irr,epw,minutes):
    f=60//minutes
    with epw.open() as fi: weather=list(csv.reader(fi))[8:]
    require(len(weather)==720,'EPW length')
    temp=np.array([float(r[6]) for r in weather]).repeat(f)
    require(len(temp)==len(irr) and irr.min()>=-1e-7,'irradiance')
    return np.clip(.96*irr/1000*(1-.004*(temp[:,None]+.03*irr-25)),0,1)
def aligned(data,minutes):
    f=10//minutes;z=data['zone'].reshape(N,f,5).mean(axis=1)
    return dict(zone=z,facility=data['facility'].reshape(N,f).mean(axis=1),hvac=data['hvac'].reshape(N,f).mean(axis=1),mean=data['mean'].reshape(N,f).mean(axis=1),warm=z.max(axis=1))
def sizing_records(db):
    with closing(sqlite3.connect(db)) as c:
        rows=c.execute('select CompType,CompName,Description,Units,Value,StrValue from ComponentSizes').fetchall()
    result={}
    for *k,v,s in rows:
        k=tuple(k);require(k not in result or result[k]==[v,s],'conflicting size records')
        result[k]=[v,s]
    return result
def compare_sizes(old,new):
    differences=[]
    for k in sorted(set(old)|set(new)):
        a=old.get(k);b=new.get(k)
        if a==b:continue
        if a and b and a[1]==b[1] and a[0] is not None and b[0] is not None and math.isclose(a[0],b[0],rel_tol=1e-8,abs_tol=1e-9):continue
        differences.append(dict(key=list(k),old=a,new=b))
    return differences
def size_gate(diffs):
    require(all(v['key'][0].lower()=='airterminal:singleduct:constantvolume:noreheat' and v['key'][2]=='Design Size Maximum Air Flow Rate' and v['old'] is not None and v['new'] is not None for v in diffs),'unresolved sizing changes')
def audit_native(folder,minutes,policy,idf):
    end=(folder/'eplusout.end').read_text().lower();err=(folder/'eplusout.err').read_text(errors='replace')
    require('completed successfully' in end and '0 severe errors' in end,'engine completion')
    require(not re.search(r'\*\*\s*(Severe|Fatal)\s*\*\*|Maximum number of iterations|maximum iterations exceeded|iteration limit',err,re.I),'engine diagnostic')
    with closing(sqlite3.connect(folder/'eplusout.sql')) as c:
        sizing=r3_core.sizing(c,idf,err)
    require(sizing['status']=='PASS','original R3 HVAC hard-size evidence gate')
    return extract(folder/'eplusout.sql',minutes,policy),sizing
def same_resolution(a,b,stop,minutes):
    f=10//minutes
    return max(delta(a[k][:stop*f],b[k][:stop*f]) for k in ['zone','facility','hvac','mean','warm'])
def npzload(p):
    with np.load(p,allow_pickle=False) as q:return {k:q[k] for k in q.files}

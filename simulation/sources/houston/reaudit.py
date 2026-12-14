"""Reconstruct prior inputs from actual SQL; no EnergyPlus execution."""
import argparse,zipfile,tempfile,shutil,hashlib
from audit import *
def archive_case(z,root,label,folder):
    for n in ('eplusout.sql','eplusout.err','eplusout.end'):
        with z.open(root+label+'/'+n) as src,(folder/n).open('wb') as dst:shutil.copyfileobj(src,dst)
def main():
    p=argparse.ArgumentParser();p.add_argument('archive',type=Path);p.add_argument('--minutes',type=int,choices=(5,10),required=True);p.add_argument('--weather',choices=('A','B'),required=True);a=p.parse_args()
    base=D/'prior'/str(a.minutes);base.mkdir(parents=True,exist_ok=True)
    ref=read_csv(D/'A41_Houston_reference_profiles.csv');solar=read_csv(D/'Houston_solar_reextracted.csv')
    man=read_csv(D/'run_manifest.csv');results=[]
    with zipfile.ZipFile(a.archive) as z:
        root=z.namelist()[0].split('/')[0]+'/'
        if a.minutes==10:root+='runs/'
        policies=POL if a.minutes==10 else ('control','sham','cap4','adaptive4')
        for pol in policies:
            label=f'H2_{a.weather}_{pol}'
            m=next(r for r in man if r['event']=='H2' and r['weather']==a.weather and r['policy']==pol)
            require(sha(D/m['idf'])==m['idf_sha256'] and sha(D/m['epw'])==m['epw_sha256'],'source hash')
            idf=D/m['idf'] if a.minutes==10 else D/f'models5/{pol}.idf'
            with tempfile.TemporaryDirectory() as td:
                folder=Path(td);archive_case(z,root,label,folder)
                x,sz=audit_native(folder,a.minutes,pol,idf);ss=sizing_records(folder/'eplusout.sql')
                rawhash=sha(folder/'eplusout.sql')
            if pol=='control':control=x
            else:require(same_resolution(control,x,N if pol=='sham' else A,a.minutes)<=1e-6,'sham/pre-event')
            if a.minutes==5:
                old=json.loads((D/'prior'/'10'/(label+'_sizes.json')).read_text());diff=compare_sizes({tuple(k):v for k,v in old},ss);size_gate(diff)
                import io
                with np.load(io.BytesIO(z.read(root+label+'/native_profiles.npz')),allow_pickle=False) as q:
                    require(set(q.files)==set(x),'npz key mismatch')
                    require(all(np.array_equal(q[k],v) or np.allclose(q[k],v,rtol=0,atol=1e-10) for k,v in x.items()),'npz differs from raw SQL')
                rows=list(csv.DictReader(z.read(root+label+'/aligned_profiles.csv').decode().splitlines()))
            elif pol!='sham':
                rows=[r for r in ref if r['event']=='H2' and r['weather']==a.weather and r['policy']==pol]
            else:rows=[]
            if rows:
                y=aligned(x,a.minutes)
                require(len(rows)==468 and [int(r['step']) for r in rows]==list(range(468)),'profile clock')
                for i,k in enumerate(ZONES):require(delta(y['zone'][A:C,i],np.array([float(r[k]) for r in rows]))<=1e-6,'zone profile')
                for k,cn in [('mean','mean_C'),('warm','warm_C'),('hvac','hvac_kW'),('facility','facility_kW')]:require(delta(y[k][A:C],np.array([float(r[cn]) for r in rows]))<=1e-6,'profile '+k)
            if pol=='control':
                f=10//a.minutes;g=pv(x['irr'].reshape(N,f,4).mean(axis=1),D/m['epw'],10)[A:C]
                rows=([r for r in solar if r['event']=='H2' and r['weather']==a.weather] if a.minutes==10 else list(csv.DictReader(z.read(root+label+'/solar_aligned.csv').decode().splitlines())))
                require(delta(g,np.array([[float(r[k]) for k in 'ENSW'] for r in rows]))<=1e-8,'solar mismatch')
            (base/(label+'_sizes.json')).write_text(json.dumps([[list(k),v] for k,v in ss.items()]))
            np.savez_compressed(base/(label+'.npz'),**x)
            results.append(dict(label=label,minutes=a.minutes,intervals=len(x['facility']),raw_SQL_sha256=rawhash,sizing=sz['status'],profile='PASS' if rows else 'NOT_APPLICABLE',status='PASS'))
            print('PASS',label,a.minutes,flush=True)
    write_csv(base/f'audit_{a.weather}.csv',results)
if __name__=='__main__':main()

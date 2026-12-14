"""Run only eight missing H2 physical cases, then close the full finite seven-policy H2 search."""
import argparse,subprocess,sys,traceback,zipfile
from datetime import datetime
from audit import *
from build_models import build
from decision import SCI,load_prior,run,solar,thermal
from decision_core import dispatch
MISSING=('cap6','adaptive6','cap8','adaptive8')
def fixed_full(fine,dest):
    old=read_csv(D/'A41_Houston_ablation_decisions.csv')
    s10=solar(fine,5,'aligned');s5=solar(fine,5,'native')
    new={k:aligned(x,5) for k,x in fine.items()}
    rows=[]
    for r in old:
        if r['criterion']!='mean_event' or r['threshold_C']!='35' or 'H2' not in r['events'] or r['status']!='FEASIBLE_UNDER_CRITERION':continue
        pol=r['policy'];n=180 if r['boundary']=='grid_restored' else 468
        c=np.array([float(r[f'roof_{k}_kWp']) for k in 'ENSW']);p,e=float(r['BESS_kW']),float(r['BESS_kWh'])
        def ev(data,sol,f):return max(dispatch(data[w,pol]['facility'][A*f:(A+n)*f]-sol[w][A*f:(A+n)*f]@c,p,e,dt=1/(6*f)) for w in 'AB')
        ea,en=ev(new,s10,1),ev(fine,s5,2)
        pa=max(thermal(new[w,pol],1)['warm_cycle'] for w in 'AB');pn=max(thermal(fine[w,pol],2)['warm_cycle'] for w in 'AB')
        def status(ee,peak):return 'ELECTRICAL_FAIL' if ee>1e-7 else 'THERMAL_FAIL' if peak>35 else 'JOINT_PASS'
        rows.append(dict(events=r['events'],roof_fraction=r['roof_fraction'],boundary=r['boundary'],policy=pol,tie_count=r['tie_count'],old_reference_peak_C=r['reference_cycle_peak_C'],old_reference_thermal_pass=r['reference_thermal_pass'],H2_aligned_EENS_kWh=ea,H2_native_EENS_kWh=en,H2_aligned_peak_C=pa,H2_native_peak_C=pn,aligned_status=status(ea,pa),native_status=status(en,pn),scope='H2_ONLY_NOT_FULL_MULTI_EVENT_RETEST' if '+' in r['events'] else 'H2_BOTH_WEATHER'))
    require(len(rows)==10,'H2-inclusive representative count')
    write_csv(dest/'R2_H2_inclusive_fixed_replay.csv',rows)
def main():
    a=argparse.ArgumentParser();a.add_argument('--energyplus-home',type=Path,default=Path('/Applications/EnergyPlus-26-1-0'));a.add_argument('--output-parent',type=Path,default=Path.home()/'Downloads');args=a.parse_args()
    home=args.energyplus_home.resolve();out=args.output_parent.resolve()/('Paper6_A58SR2_'+datetime.now().strftime('%Y%m%d_%H%M%S'));out.mkdir(parents=True,exist_ok=False)
    status={'status':'FAIL_OR_INCOMPLETE','scope':'Houston H2 only, all 7 R2 scientific policies, fixed decision cadence','historical_G2':'FAIL_PRESERVED','runs':{},'errors':{},'native_execution':0,'convergence_claim':False,'publication_ready':False}
    rc=1
    try:
        for line in (D/'SHA256SUMS').read_text().splitlines():
            h,n=line.split('  ',1);require(sha(D/n)==h,'package hash '+n)
        manifest=[r for r in read_csv(D/'run_manifest.csv') if r['event']=='H2'];require(len(manifest)==16,'manifest')
        for r in manifest:
            require(sha(D/r['idf'])==r['idf_sha256'] and sha(D/r['epw'])==r['epw_sha256'],'original source hash')
            pol=r['policy'];require((D/f'models5/{pol}.idf').read_text()==build((D/r['idf']).read_text(),pol),'model derivation')
        old=load_prior(10);fine=load_prior(5,('control','cap4','adaptive4'))
        run(old,10,'aligned','ALL_SEVEN_POLICIES_H2',out,'historical',True)
        v=subprocess.run([str(home/'energyplus'),'--version'],capture_output=True,text=True,check=True)
        status['engine_version']=(v.stdout+v.stderr).strip();require('26.1.0-6f2e40d102' in status['engine_version'],'different EnergyPlus build')
        for pol in MISSING:
            for w in 'AB':
                r=next(r for r in manifest if r['weather']==w and r['policy']==pol)
                label=f'H2_{w}_{pol}';folder=out/label;folder.mkdir()
                print('RUN 5min',label,flush=True)
                try:
                    idf=D/f'models5/{pol}.idf';epw=D/r['epw']
                    cmd=[str(home/'energyplus'),'-w',str(epw),'-d',str(folder),str(idf)]
                    q=subprocess.run(cmd,capture_output=True,text=True);(folder/'console.log').write_text(q.stdout+q.stderr)
                    require(q.returncode==0,'engine returncode '+str(q.returncode));status['native_execution']+=1
                    x,sz=audit_native(folder,5,pol,idf)
                    (folder/'sizing_audit.json').write_text(json.dumps(sz,indent=2))
                    bas=json.loads((D/'prior'/'10'/f'{label}_sizes.json').read_text());diff=compare_sizes({tuple(k):v for k,v in bas},sizing_records(folder/'eplusout.sql'))
                    (folder/'size_differences.json').write_text(json.dumps(diff,indent=2));size_gate(diff)
                    require(same_resolution(fine[w,'control'],x,A,5)<=1e-6,'pre-event mismatch')
                    y=aligned(x,5);b=old[w,pol]
                    rep=dict(status='PASS_NATIVE_QA',sizing_design_report_differences=len(diff),zone_max_aligned_delta_C=delta(y['zone'][A:C],b['zone'][A:C]),old_warm_cycle_C=float(b['warm'][A:C].max()),new_aligned_warm_cycle_C=float(y['warm'][A:C].max()),new_native_warm_cycle_C=float(x['warm'][2*A:2*C].max()),old_outage_kWh=float(b['facility'][A:B].sum()/6),new_outage_kWh=float(y['facility'][A:B].sum()/6),changed_outage_command_blocks=int(np.any(x['flags'][2*A:2*B:2]!=b['flags'][A:B],axis=1).sum()),native_cap_peak_kW=float(x['native_cap_peak_kW']))
                    status['runs'][label]=rep;fine[w,pol]=x
                    np.savez_compressed(folder/'native_profiles.npz',**x)
                    print('AUDIT',label,'PASS_NATIVE_QA',flush=True)
                except Exception:
                    status['errors'][label]=traceback.format_exc();print(status['errors'][label],file=sys.stderr)
                (out/'suite_status.json').write_text(json.dumps(status,indent=2))
        require(not status['errors'] and len(fine)==14,'incomplete native audit; no mixed-resolution reoptimization')
        for mode in ('aligned','native'):
            run(fine,5,mode,'ALL_SEVEN_POLICIES_H2',out,'new_'+mode)
        fixed_full(fine,out)
        status['status']='COMPLETED_H2_FULL_POLICY_DIAGNOSTICS'
        status['scientific_profiles_5min']=len(fine)
        status['historical_contexts_verified']=72;status['new_aligned_contexts']=72;status['new_native_contexts']=72
        status['interpretation']='Compare classifications/costs; not all-event, cross-climate or numerical convergence certification.'
        rc=0
    except BaseException:
        status['suite_error']=traceback.format_exc();print(status['suite_error'],file=sys.stderr)
    finally:
        (out/'suite_status.json').write_text(json.dumps(status,indent=2))
        keep={'eplusout.sql','eplusout.err','eplusout.end','eplusout.eio','eplusout.rdd','eplusout.mdd','console.log','sizing_audit.json','size_differences.json','native_profiles.npz','suite_status.json'}
        zpath=out.with_name(out.name+'_Results.zip')
        with zipfile.ZipFile(zpath,'w',zipfile.ZIP_DEFLATED) as z:
            for f in sorted(out.rglob('*')):
                if f.is_file() and (f.name in keep or f.parent==out and f.suffix=='.csv'):z.write(f,out.name+'/'+f.relative_to(out).as_posix())
        print('RESULT:',status['status']);print('UPLOAD:',zpath)
    return rc
if __name__=='__main__':sys.exit(main())

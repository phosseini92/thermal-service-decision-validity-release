"""Independent re-evaluation of R2 primary representative designs against audited H2 profiles."""
from decision import *
def replay(dest):
    original=read_csv(D/'A41_Houston_ablation_decisions.csv')
    prior=read_csv(D/'SR1/fixed_selection_H2_replay.csv')
    fine=load_prior(5,('control','cap4','adaptive4'));coarse=load_prior(10)
    s10=solar(fine,5,'aligned');s5=solar(fine,5,'native')
    oldsol=solar(coarse,10,'aligned')
    new={k:aligned(x,5) for k,x in fine.items()}
    out=[]
    for r in prior:
        if not r['new_H2_status']:continue
        ref=next(q for q in original if q['criterion']=='mean_event' and int(q['threshold_C'])==35 and all(q[k]==r[k] for k in ('events','boundary','policy')) and float(q['roof_fraction'])==float(r['roof_fraction']))
        pol=ref['policy'];n=180 if r['boundary']=='grid_restored' else 468
        c=np.array([float(ref[f'roof_{k}_kWp']) for k in 'ENSW']);p,e=float(ref['BESS_kW']),float(ref['BESS_kWh'])
        def ev(data,sol,f):return max(dispatch(data[w,pol]['facility'][A*f:(A+n)*f]-sol[w][A*f:(A+n)*f]@c,p,e,dt=1/(6*f)) for w in 'AB')
        old=ev(coarse,oldsol,1);ee=ev(new,s10,1);native=ev(fine,s5,2)
        peak=max(thermal(new[w,pol],1)['warm_cycle'] for w in 'AB');peak5=max(thermal(fine[w,pol],2)['warm_cycle'] for w in 'AB')
        mean=max(thermal(new[w,pol],1)['mean_event'] for w in 'AB')
        label='ELECTRICAL_FAIL' if ee>1e-7 else 'THERMAL_FAIL' if peak>35 else 'JOINT_PASS'
        label5='ELECTRICAL_FAIL' if native>1e-7 else 'THERMAL_FAIL' if peak5>35 else 'JOINT_PASS'
        require(old<=1e-7,'old H2 dispatch')
        require(abs(ee-float(r['new_H2_EENS_10min_kWh']))<=1e-7 and abs(native-float(r['new_H2_EENS_5min_kWh']))<=1e-7 and abs(peak-float(r['new_H2_peak_C']))<=1e-8 and label==r['new_H2_status'],'SR1 replay mismatch')
        out.append(dict(source_row=r['source_row'],events=r['events'],roof_fraction=r['roof_fraction'],boundary=r['boundary'],policy=pol,tie_count=r['tie_count'],old_H2_EENS_kWh=old,aligned_EENS_kWh=ee,native_EENS_kWh=native,aligned_peak_C=peak,native_peak_C=peak5,aligned_mean_event_C=mean,aligned_status=label,native_status=label5,scope='H2_ONLY_FIXED_REPRESENTATIVE_DESIGN'))
    require(len(out)==9,'replay coverage');write_csv(dest/'SR1_fixed_replay_independent.csv',out)
    return out
if __name__=='__main__':replay(D/'offline');print('9/9 fixed H2 replays reproduced')

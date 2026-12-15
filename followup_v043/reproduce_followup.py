"""Reproduce scoped v0.4.3 follow-up against the v0.4.2 public inputs. No network or original SQL required."""
from pathlib import Path
import argparse,csv,hashlib,shutil,subprocess,sys,json,tempfile
import numpy as np,pandas as pd
ROOT=Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('--a41',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--alternate',action='store_true');a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory() as tmp:
 w=Path(tmp);d=w/'Paper6_v0.4.2A41_inputs';d.mkdir()
 with (ROOT/'input_hashes.csv').open() as f:
  for r in csv.DictReader(f):
   src=a.a41/r['file'];assert hashlib.sha256(src.read_bytes()).hexdigest()==r['sha256'],src;shutil.copy2(src,d/src.name)
 for n in ['analysis.py','alternate_dispatch.py','qualify_profiles.py','figures.py']:shutil.copy2(ROOT/n,w/n)
 for n in [ 'alternate_dispatch.py' if a.alternate else 'analysis.py','qualify_profiles.py','figures.py']:subprocess.run([sys.executable,str(w/n)],check=True)
 expected={'asset_ties.csv','baseline_regression.csv','conditional_robust_cost_regimes.csv','exact_regimes.csv','exact_regimes_qualified.csv','frozen_SOC_replay.csv','invalid_band_summary.csv','policy_thresholds.csv','scenario_comparisons.csv','summary.csv'}
 actual={x.name for x in (w/'results').glob('*.csv')}
 if actual != expected: raise RuntimeError(f'Unexpected table set: missing={expected-actual}; extra={actual-expected}')
 expected_figures={'R1_decision_regimes.pdf','R1_SOC_robustness.pdf'}
 if {x.name for x in (w/'figures').glob('*.pdf')} != expected_figures: raise RuntimeError('Unexpected figure set')
 records=[]
 for path in sorted((w/'results').glob('*.csv')):
  x=pd.read_csv(path);y=pd.read_csv(ROOT/'reference_results'/path.name);assert x.shape==y.shape and list(x.columns)==list(y.columns),path.name
  match=np.ones(len(x),bool)
  for c in x:
   if pd.api.types.is_numeric_dtype(x[c]):match &= np.isclose(x[c],y[c],rtol=0,atol=1e-7,equal_nan=True)
   else:match &= (x[c].fillna('NULL')==y[c].fillna('NULL')).to_numpy()
  records.append({'file':path.name,'rows':len(x),'passed':int(match.sum())});shutil.copy2(path,a.out/path.name)
  assert match.all(),(path.name,int((~match).sum()))
 for path in (w/'figures').glob('*.pdf'):shutil.copy2(path,a.out/path.name)
 (a.out/'report.json').write_text(json.dumps({'status':'PASS','alternate':a.alternate,'tables':records,'native_SQL_reexecuted':False,'native_EnergyPlus_reexecuted':False},indent=2))

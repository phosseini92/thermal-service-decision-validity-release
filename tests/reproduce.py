"""Run original computations in disposable copy; verify against unchanged references."""
import argparse,csv,hashlib,json,shutil,subprocess,sys,tempfile,time,platform,os
from importlib.metadata import version
from importlib.metadata import PackageNotFoundError
import numpy as np
from pathlib import Path
import pandas as pd
from PIL import Image,ImageChops
ROOT=Path(__file__).resolve().parents[1]
def equal(a,b):pd.testing.assert_frame_equal(pd.read_csv(a),pd.read_csv(b),check_exact=False,rtol=1e-10,atol=1e-7)
def run(*args):
 p=subprocess.run([sys.executable,*map(str,args)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True);print(p.stdout,flush=True)
 if p.returncode:raise RuntimeError(f'exit {p.returncode}: {args[0]}')
 return p.stdout
def output_detail(stdout):
 # Two original auditors emit complete JSON objects, not one-line statuses.
 try:return json.loads(stdout.strip())
 except json.JSONDecodeError:return stdout.strip().splitlines()[-1] if stdout.strip() else '(no stdout)'
def image_diagnostic(new,old):
 with Image.open(new,formats=['PNG']) as a,Image.open(old,formats=['PNG']) as b:
  a=a.convert('RGB');b=b.convert('RGB');d={'reference_size':list(b.size),'generated_size':list(a.size),'identical_pixels':False}
  if a.size==b.size:
   delta=ImageChops.difference(a,b);bbox=delta.getbbox()
   if bbox is None:d.update(identical_pixels=True,changed_pixel_fraction=0.0,mean_absolute_channel_difference=0.0,max_absolute_channel_difference=0,difference_bbox=None)
   else:
    diff=np.asarray(delta);mask=np.any(diff!=0,axis=2)
    d.update(changed_pixel_fraction=float(mask.mean()),mean_absolute_channel_difference=float(diff.mean()),max_absolute_channel_difference=int(diff.max()),difference_bbox=bbox)
  return d
def local_sha():
 try:return subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True,stderr=subprocess.DEVNULL).strip()
 except (OSError,subprocess.CalledProcessError):return None
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--report',type=Path,default=ROOT/'build/report.json');ap.add_argument('--quick',action='store_true');ap.add_argument('--figures-dir',type=Path,help='Optional export of regenerated PNGs and diagnostics');ap.add_argument('--external-root',type=Path,help='Authorised local tree containing all withheld original paths; never copied into repository');a=ap.parse_args();results=[]
 if a.quick:ap.error('--quick is not a release qualification mode')
 if a.external_root:a.external_root=a.external_root.resolve()
 a.report=a.report.resolve();a.report.parent.mkdir(parents=True,exist_ok=True)
 if a.figures_dir:a.figures_dir=a.figures_dir.resolve();a.figures_dir.mkdir(parents=True,exist_ok=True)
 environment={'python':platform.python_version(),'platform':platform.platform(),'machine':platform.machine(),'packages':{x:version(x) for x in ('numpy','pandas','matplotlib','pillow')},'git_sha':os.environ.get('GITHUB_SHA') or local_sha(), 'scope':'restored-originals' if a.external_root else 'public-offline'}
 (a.report.parent/(a.report.stem+'_environment.json')).write_text(json.dumps(environment,indent=2)+'\n')
 def gate(name,fn):
  t=time.monotonic()
  try:d=fn();s='PASS'
  except Exception as e:d=repr(e);s='FAIL'
  results.append(dict(gate=name,status=s,detail=d,seconds=round(time.monotonic()-t,2)));print(s,name,d,flush=True);a.report.parent.mkdir(parents=True,exist_ok=True);a.report.write_text(json.dumps(results,indent=2)+'\n')
 def read_manifest(name):
  return list(csv.DictReader((ROOT/'provenance'/name).open()))
 retained=read_manifest('source_map.csv'); withheld=read_manifest('external_originals.csv')
 def integrity():
  paths=[x['repository_path'] for x in retained+withheld];assert len(paths)==473 and len(set(paths))==473
  for x in retained:
   p=ROOT/x['repository_path'];assert p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==x['sha256_original'],p
  for x in withheld:
   p=ROOT/x['repository_path'];assert not p.exists(),f'Withheld original present in release tree: {p}'
   if a.external_root:
    q=a.external_root/x['repository_path'];assert q.is_file() and hashlib.sha256(q.read_bytes()).hexdigest()==x['sha256_original'],q
  return {'retained_verified':len(retained),'external_verified':len(withheld) if a.external_root else 0,'external_not_distributed':len(withheld),'original_manifest_total':473}
 def skip(name,reason):
  results.append(dict(gate=name,status='NOT_RUN_EXTERNAL_INPUTS',detail=reason,seconds=0.0));a.report.write_text(json.dumps(results,indent=2)+'\n');print('NOT_RUN_EXTERNAL_INPUTS',name,flush=True)
 gate('source integrity',integrity)
 if results[-1]['status']!='PASS':return 1
 with tempfile.TemporaryDirectory(prefix='tsdv-p2r2-') as td:
  w=Path(td)/'work';shutil.copytree(ROOT,w,ignore=shutil.ignore_patterns('.git','.venv*','venv','build','__pycache__','.DS_Store','.env','.env.*'));r=w/'reproducibility';ref=ROOT/'reproducibility';h=w/'simulation/sources/houston'
  if a.external_root:
   for x in withheld:
    n=x['repository_path'];p=w/n;p.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(a.external_root/n,p);assert hashlib.sha256(p.read_bytes()).hexdigest()==x['sha256_original']
  for label,p in [('core claims',w/'analysis/check_core_claims.py'),('SR3 claims',r/'editorial/verify_sr3.py'),('profile and cost audit',r/'editorial/verify_a62.py'),('A41 paired audit',r/'upstream/R2/scripts/verify_r1.py'),('R2 claims',r/'upstream/R2/scripts/verify_claims.py')]:gate(label,lambda p=p:output_detail(run(p)))
  if a.external_root:gate('six-case native preflight (no engine)',lambda:output_detail(run(w/'simulation/native_check.py')))
  else:skip('six-case native preflight (no engine)','Exact external model/weather inputs not redistributed; prior private native evidence is separate.')
  def margins():
   run(r/'upstream/A61/reproduce_margins.py');p=r/'upstream/A61/results';q=ref/'upstream/A61/results';names=sorted(x.name for x in q.glob('*.csv'))
   for n in names:equal(p/n,q/n)
   assert (p/'audit_summary.json').read_text()==(q/'audit_summary.json').read_text()
   return {'tables':len(names),'margin_rows':len(pd.read_csv(p/'Decision_Margins.csv')),'scenario_rows':len(pd.read_csv(p/'Scenario_Exceedance.csv'))}
  gate('regenerate decision margins',margins)
  def figures():
   pairs=[((r/'upstream/R2/figures' if i<=6 else r/'figures')/f'Fig{i}.png',ref/'figures'/f'Fig{i}.png') for i in range(1,8)]+[(w/'A63/results'/n,ROOT/'A63/results'/n) for n in ['decision_margin_stress.png','diagnostic_margin_cost_map.png']]
   # Delete copied reference outputs first: the gate must see newly generated files.
   for p,q in pairs:p.unlink(missing_ok=True)
   for n in (ROOT/'A63/results').glob('*.csv'):(w/'A63/results'/n.name).unlink(missing_ok=True)
   run(r/'upstream/R2/scripts/generate_figures.py');run(r/'editorial/generate_figure7.py');run(w/'A63/analysis/decision_stress.py')
   for n in (ROOT/'A63/results').glob('*.csv'):equal(w/'A63/results'/n.name,n)
   summary_names=['criterion_counts.csv','invalid_choice_corrections.csv','transfer_counts.csv','frozen_replay_summary.csv','figure4_example_selection.csv']
   for n in summary_names:equal(r/'upstream/R2'/n,ROOT/'evidence'/n)
   diagnostics={}
   for p,q in pairs:
    if not p.is_file():raise RuntimeError(f'Figure was not regenerated: {p.name}')
    diagnostics[p.name]=image_diagnostic(p,q)
    if a.figures_dir:shutil.copy2(p,a.figures_dir/p.name)
   same=[x['identical_pixels'] for x in diagnostics.values()]
   if a.figures_dir:(a.figures_dir/'image_diagnostics.json').write_text(json.dumps(diagnostics,indent=2)+'\n')
   return {'regenerated_figures':len(pairs),'identical_pixels':sum(same),'pixel_flags':same,'figure_diagnostics':diagnostics,'main_figure_summary_tables':len(summary_names),'stress_tables':len(list((ROOT/'A63/results').glob('*.csv')))}
  gate('regenerate figures and uncertainty tables',figures)
  if not a.quick:
   if a.external_root:gate('SR2 original unit tests',lambda:run(h/'test_sr2.py').strip())
   else:skip('SR2 original unit tests','Original suite depends on external IDFs and EPWs; no PASS inferred.')
   def opt():
    o=w/'optimization/A41';q=ROOT/'optimization/A41';run(o/'run.py');names=['cost_scenarios.csv','reoptimized_decisions.csv','bidirectional_transfer.csv','economic_summary.csv','baseline_regression.csv','local_constraint_margins.csv','scenario_swap_diagnostics.csv','swap_by_design.csv','tied_optimum_transfer.csv']
    for n in names:equal(o/n,q/n)
    return {'tables':len(names),'design_rows':len(pd.read_csv(o/'reoptimized_decisions.csv')),'transfer_rows':len(pd.read_csv(o/'bidirectional_transfer.csv')),'regression_rows':len(pd.read_csv(o/'baseline_regression.csv'))}
   gate('A41 reoptimization from profiles',opt)
   def h2():
    out=w/'build/h2';out.parent.mkdir(exist_ok=True);run(w/'tests/replay_h2.py',h,w/'optimization/H2_inputs',out)
    names=sorted(x.name for x in (ROOT/'optimization/H2_reference').glob('*.csv'))
    for n in names:equal(out/n,ROOT/'optimization/H2_reference'/n)
    return {'tables':len(names),'rows':sum(len(pd.read_csv(out/n)) for n in names)}
   if a.external_root:gate('H2 reoptimization from archived arrays',h2)
   else:skip('H2 reoptimization from archived arrays','Original H2 solar calculation needs exact external EPWs; no PASS inferred.')
 expected_skips=0 if a.external_root else 3
 return int(len(results)!=12 or sum(x['status']=='NOT_RUN_EXTERNAL_INPUTS' for x in results)!=expected_skips or any(x['status'] not in ('PASS','NOT_RUN_EXTERNAL_INPUTS') for x in results))
if __name__=='__main__':sys.exit(main())

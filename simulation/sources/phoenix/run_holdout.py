"""Mac runner: immutable inputs, fresh output, always zip logs including failures."""
import argparse,csv,hashlib,os,sys,subprocess,shutil,traceback,zipfile,platform
from pathlib import Path
from datetime import datetime
D=Path(__file__).resolve().parent

def main():
 p=argparse.ArgumentParser();p.add_argument('--engine',type=Path,default=Path('/Applications/EnergyPlus-26-1-0/energyplus'));p.add_argument('--out',type=Path);a=p.parse_args();out=(a.out or Path.home()/'Desktop'/f'Paper6_A10_{datetime.now():%Y%m%d_%H%M%S}').resolve();out.mkdir(parents=True,exist_ok=False);(out/'runs').mkdir();code=1
 try:
  for line in (D/'SHA256SUMS').read_text().splitlines():
   h,n=line.split(maxsplit=1);assert hashlib.sha256((D/n).read_bytes()).hexdigest()==h,n
  import numpy,pandas
  version=subprocess.check_output([str(a.engine),'--version'],text=True,stderr=subprocess.STDOUT);assert '26.1' in version,version
  (out/'environment.txt').write_text(version+'\n'+sys.version+'\n'+platform.platform()+f'\nnumpy {numpy.__version__}\npandas {pandas.__version__}\n')
  for name in ['run_manifest.csv','SHA256SUMS','source_hashes.json','protocol.json']:shutil.copy2(D/name,out/name)
  for x in csv.DictReader((D/'run_manifest.csv').open()):
   run=out/'runs'/f"{x['event']}_{x['weather']}_{x['policy']}";run.mkdir();print('RUN',run.name,flush=True)
   with (run/'console.log').open('w') as log:
    r=subprocess.run([str(a.engine),'-w',str(D/x['epw']),'-d',str(run),str(D/x['idf'])],stdout=log,stderr=subprocess.STDOUT)
   if r.returncode or not (run/'eplusout.end').exists() or 'completed successfully' not in (run/'eplusout.end').read_text().lower() or '0 severe errors' not in (run/'eplusout.end').read_text().lower() or not (run/'eplusout.sql').exists():raise RuntimeError('EnergyPlus failed: '+str(run))
  code=subprocess.run([sys.executable,str(D/'audit_holdout.py'),str(out)]).returncode
 except Exception:
  (out/'failure.txt').write_text(traceback.format_exc());print(traceback.format_exc(),flush=True)
 finally:
  (out/'execution_status.txt').write_text(f'Execution / QA exit code: {code}\n')
  # Retain SQL and all diagnostics; no need to send duplicate high-volume ESO/MTR when SQL exists.
  dest=out.with_name(out.name+'_Results.zip')
  with zipfile.ZipFile(dest,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
   for f in sorted(out.rglob('*')):
    if f.is_file() and not (f.name in ('eplusout.eso','eplusout.mtr') and (f.parent/'eplusout.sql').exists()):z.write(f,Path(out.name)/f.relative_to(out))
  print('Execution / QA exit code:',code,'\nResults ZIP:',dest,flush=True)
 return code
if __name__=='__main__':sys.exit(main())

"""Read-only pattern-based audit of reachable Git history. No secret values printed.
Run locally (not as proof of absence of all secrets). Review findings privately.
"""
import argparse, csv, io, json, re, subprocess, zipfile
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
def git(*a):return subprocess.check_output(['git','-C',str(ROOT),*a])
PATTERNS={
 'private_key':rb'-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----',
 'github_token':rb'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{35,})\b',
 'aws_access_key':rb'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b',
 'api_token':rb'\b(?:sk-[A-Za-z0-9_-]{30,}|xox[baprs]-[A-Za-z0-9-]{20,})\b',
 'credential_assignment':rb'(?i)(?:password|api[_-]?key|access[_-]?token|client[_-]?secret)\s*[=:]\s*[\"\'][^\"\'\r\n]{12,}[\"\']',
 'credential_url':rb'https?://[^/\s:@]+:[^/\s@]+@',
 'absolute_local_path':rb'(?i)(?:/Users/[^/\s]+/|/home/[^/\s]+/|/mnt/data/|[A-Z]:\\Users\\)',
 'email_address':rb'(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b',
}
# Construct scanner patterns at run-time; exclude its own source from text scan to avoid self-matches.
SECRET=set(PATTERNS)-{'absolute_local_path','email_address'}
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,default=ROOT/'build/privacy_audit.json');a=ap.parse_args()
 objects=[x.split(b' ',1) for x in git('rev-list','--objects','--all').splitlines()]
 findings=[];blobs=0;binary=0;npz_count=0;png_count=0;object_arrays=0;errors=[];excluded_types=[]
 def scan(data,path,sha):
  if path=='tests/audit_repository.py':return
  for kind,pattern in PATTERNS.items():
   matches=list(re.finditer(pattern,data))
   if matches:findings.append({'blob':sha,'path':path,'kind':kind,'count':len(matches)})
 for obj in objects:
  sha=obj[0].decode();path=obj[1].decode(errors='replace') if len(obj)>1 else ''
  if git('cat-file','-t',sha).strip()!=b'blob':continue
  blobs+=1;data=git('cat-file','blob',sha);ext=Path(path).suffix.lower()
  if ext=='.npz':
   npz_count+=1;binary+=1
   try:
    with np.load(io.BytesIO(data),allow_pickle=False) as archive:
     for k in archive.files:
      try:
       arr=archive[k]
       if arr.dtype.kind in 'US':scan(str(arr.tolist()).encode(),path+'::'+k,sha)
      except ValueError:object_arrays+=1;errors.append({'path':path,'error':'array could not be safely loaded without pickle'})
   except Exception as e:errors.append({'path':path,'error':type(e).__name__})
  elif ext=='.png':
   png_count+=1;binary+=1
   try:
    with Image.open(io.BytesIO(data)) as img:scan(repr(img.info).encode(),path+'::metadata',sha)
   except Exception as e:errors.append({'path':path,'error':type(e).__name__})
  elif b'\0' in data[:8192]:
   binary+=1;excluded_types.append(path)
  else:scan(data,path,sha)
  if ext in ('.pdf','.docx','.zip','.sql','.pem','.key','.p12','.pfx') or Path(path).name in ('.env','id_rsa','id_ed25519'):
   findings.append({'blob':sha,'path':path,'kind':'restricted_file_type_review','count':1})
 commits=[]
 for line in git('log','--all','--format=%H%x09%ae%x09%ce').decode().splitlines():
  sha,author,committer=line.split('\t');classify=lambda e:'placeholder' if e.endswith('@example.invalid') else 'noreply' if e.endswith('@users.noreply.github.com') else 'review_identity'
  commits.append({'commit':sha,'author_email_type':classify(author),'committer_email_type':classify(committer)})
 result={'scope':'Reachable refs in local clone; text blobs, PNG metadata, NPZ strings; no remote or hidden service objects. Pattern scan cannot prove absence of all secrets. Values suppressed.', 'objects':len(objects),'blobs':blobs,'binary_blobs':binary,'npz_blobs':npz_count,'png_blobs':png_count,'object_arrays':object_arrays,'unknown_binary_paths':excluded_types,'errors':errors,'findings':findings,'secret_pattern_findings':sum(x['kind'] in SECRET for x in findings),'commit_identity_review':commits}
 a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('findings','commit_identity_review')},indent=2));print('Findings:',len(findings));return int(result['secret_pattern_findings']>0 or bool(errors) or bool(excluded_types))
if __name__=='__main__':raise SystemExit(main())

import sys,numpy as np
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from decision import run,load_prior
from run_sr2 import fixed_full
i,o=map(Path,sys.argv[2:]);o.mkdir(exist_ok=True);fine={}
for p in sorted(i.glob('*/native_profiles.npz')):
 _,w,pol=p.parent.name.split('_')
 if pol=='sham':continue
 with np.load(p,allow_pickle=False) as z:fine[w,pol]={k:z[k] for k in z.files}
assert len(fine)==14
run(load_prior(10),10,'aligned','ALL_SEVEN_POLICIES_H2',o,'historical',True)
for mode in ('aligned','native'):run(fine,5,mode,'ALL_SEVEN_POLICIES_H2',o,'new_'+mode)
fixed_full(fine,o)

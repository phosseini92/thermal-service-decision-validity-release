"""Independent executable specification of the generated Erl allocator (integer W)."""
from pathlib import Path
import json,math
ROOT=Path(__file__).resolve().parent
A=json.loads((ROOT/'results/allocation.json').read_text())
BOUNDS=tuple(round(x*1000) for x in A['coil_reserved_kW']); FAN=round(A['fan_reserved_kW']*1000)

def select(cap,temperatures):
    if cap not in (4,6,8) or len(temperatures)!=5 or not all(math.isfinite(t) for t in temperatures):raise ValueError('invalid controller inputs')
    remaining=cap*1000-FAN;selected=[0]*5
    for i in sorted(range(5),key=lambda i:(-temperatures[i],i)):
        if BOUNDS[i]<=remaining:
            selected[i]=1;remaining-=BOUNDS[i]
    return tuple(selected)

def reserved(flags):return FAN+sum(b*f for b,f in zip(BOUNDS,flags))

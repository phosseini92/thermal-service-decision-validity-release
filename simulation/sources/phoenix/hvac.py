"""Curve-based, budget-limited DX cooling component. Not an EnergyPlus emulator.
No future delivered cooling required. Inlet wet-bulb, flow and sensible fraction
are independent inputs/assumptions; the thermostat, air mixing and fan controls
remain to be coupled. kW, degC, dimensionless fractions.
"""
import json, math
from pathlib import Path
DATA=json.loads(Path(__file__).with_name('equipment.json').read_text())
COILS=DATA['coils']; CURVES=DATA['curves']
def clip(x,a,b):return min(max(x,a),b)
def curve(name,x,y=None):
    v=CURVES[name]['values']
    if len(v)==5:
        a,b,c,lo,hi=v;xx=clip(x,lo,hi);return a+b*xx+c*xx*xx,xx!=x
    a,b,c,d,e,f,xlo,xhi,ylo,yhi=v;xx=clip(x,xlo,xhi);yy=clip(y,ylo,yhi)
    return a+b*xx+c*xx*xx+d*yy+e*yy*yy+f*xx*yy,xx!=x or yy!=y

def full_load(coil,tout,twb=19.4,flow_fraction=1.0):
    cap,a=curve('SmDXalt_CapFT',twb,tout);cf,b=curve('SmDXalt_CapFF',flow_fraction)
    eir,c=curve('SmDXalt_EIRFT',twb,tout);ef,d=curve('SmDXalt_EIRFF',flow_fraction)
    q=coil['capacity_kW']*cap*cf; p=q*eir*ef/coil['cop']
    if not(q>0 and p>0):raise ValueError('Invalid curve output')
    return q,p,bool(a or b or c or d)
def power_limited(coil,tout,budget_kW,request_kW=math.inf,twb=19.4,flow_fraction=1.,shr=None,available=True):
    """Budget is compressor/condenser electricity AFTER reserving fan and other loads.
    request_kW is requested *gross total* cooling. Output is gross coil sensible,
    NOT net zone cooling. No credit for cooling if availability is off.
    Assumes fixed inputs across the modeled interval, single-speed cycling.
    """
    if budget_kW<0 or request_kW<0:raise ValueError('Negative budget or request')
    shr=coil['shr'] if shr is None else shr
    if not 0<=shr<=1:raise ValueError('SHR outside [0,1]')
    qfull,pfull,outside=full_load(coil,tout,twb,flow_fraction)
    # PLF = 0.85 + 0.15 PLR for this exact IDF. P=Pfull*PLR/PLF.
    a,b,c,_,_=CURVES['SmDXalt_PLR']['values'];assert c==0 and a>0 and b>=0 and abs(a+b-1)<1e-9
    f=clip(budget_kW/pfull,0,1)
    plr=min(1.,a*f/(1-b*f),request_kW/qfull) if available else 0.
    plf=a+b*plr;rtf=plr/plf; p=pfull*rtf;q=qfull*plr
    return dict(electric_kW=p,total_kW=q,sensible_kW=q*shr,latent_kW=q*(1-shr),runtime_fraction=rtf,plr=plr,curve_input_clipped=outside,full_electric_kW=pfull,full_total_kW=qfull)

def fan_rated(coil):return coil['flow']*coil['fan_pressure_Pa']/coil['fan_eff']/1000

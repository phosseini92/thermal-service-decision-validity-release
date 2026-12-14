"""A.0.2 executable mathematical primitives. No real-building screening results.
Pure Python, finite input checks, mathematical zero-shortage criterion.
"""
import math


def finite_seq(a):
    a=tuple(float(x) for x in a)
    if not a or not all(math.isfinite(x) for x in a): raise ValueError('non-finite or empty sequence')
    return a


def validate_battery(p,e=None,dt=1/6,eta_c=.95,eta_d=.95,s0=.9,lo=.1,hi=.9):
    a=[p,dt,eta_c,eta_d,s0,lo,hi]+([] if e is None else [e])
    if not all(math.isfinite(x) for x in a) or p<0 or (e is not None and e<0) or dt<=0 or not (0<eta_c<=1 and 0<eta_d<=1 and 0<=lo<=s0<=hi<=1 and hi>lo): raise ValueError('invalid battery')


def electrical_margins(net,p,e,dt=1/6,eta_c=.95,eta_d=.95,s0=.9,lo=.1,hi=.9):
    """gP (kW), gWindow (kWh), gPrefix (kWh); <=0 iff exact zero shortage.
    Positive net is facility demand less PV AC. Charge power = discharge power.
    No terminal SOC constraint. Prefix handles initial SOC below upper bound.
    """
    net=finite_seq(net);validate_battery(p,e,dt,eta_c,eta_d,s0,lo,hi)
    prefix=mp=draw=md=0.
    for n in net:
        v=dt*(max(n,0)/eta_d-eta_c*min(max(-n,0),p))
        prefix+=v;mp=max(mp,prefix);draw=max(0.,draw+v);md=max(md,draw)
    return max(0.,max(net))-p,md-(hi-lo)*e,mp-(s0-lo)*e


def required_energy(net,p,dt=1/6,eta_c=.95,eta_d=.95,s0=.9,lo=.1,hi=.9):
    g,w,b=electrical_margins(net,p,0.,dt,eta_c,eta_d,s0,lo,hi)
    if g>0: return math.inf
    if s0==lo and b>0: return math.inf
    return max(w/(hi-lo),b/(s0-lo) if s0>lo else 0.)


def dispatch(net,p,e,dt=1/6,eta_c=.95,eta_d=.95,s0=.9,lo=.1,hi=.9):
    net=finite_seq(net);validate_battery(p,e,dt,eta_c,eta_d,s0,lo,hi)
    soc=s0*e; eens=0.
    for n in net:
        ch=min(max(-n,0),p,max(0.,hi*e-soc)/(eta_c*dt))
        dis=min(max(n,0),p,max(0.,soc-lo*e)*eta_d/dt)
        eens+=dt*(max(n,0)-dis);soc+=dt*(eta_c*ch-dis/eta_d)
        if not lo*e-1e-9<=soc<=hi*e+1e-9: raise ArithmeticError('SOC balance')
    return eens


def _interval(a,b):
    a,b=finite_seq(a),finite_seq(b)
    if len(a)!=len(b) or any(x>y for x,y in zip(a,b)):raise ValueError('invalid intervals')
    return a,b


def constraint_intervals(temp_lo,temp_hi,net_lo,net_hi,limit,p,e,**battery):
    tl,tu=_interval(temp_lo,temp_hi);nl,nu=_interval(net_lo,net_hi)
    if not math.isfinite(limit):raise ValueError('invalid limit')
    gl=electrical_margins(nl,p,e,**battery);gu=electrical_margins(nu,p,e,**battery)
    return ((max(tl)-limit,max(tu)-limit),*zip(gl,gu))


def classify(intervals,supported=True,tol=1e-9):
    """Numerically cautious, never calls an empirical envelope a certificate.
    A zero-width interval at zero escalates (unless separately reference verified).
    """
    if not math.isfinite(tol) or tol<0:raise ValueError('invalid tolerance')
    if not supported:return 'ESCALATE'
    intervals=tuple(intervals)
    if not intervals:raise ValueError('no constraints')
    for l,u in intervals:
        if not math.isfinite(l) or not math.isfinite(u) or l>u:raise ValueError('invalid bounds')
    if any(l>tol for l,u in intervals):return 'REJECT'
    if all(u<-tol for l,u in intervals):return 'ACCEPT'
    return 'ESCALATE'


def cost_bracket(cost,status):
    """Conditional feasible-set cost interval; status includes verified results.
    No certificate for empirical classifications without valid coverage.
    """
    cost=finite_seq(cost);status=tuple(status)
    if len(cost)!=len(status) or any(c<0 for c in cost) or not set(status)<= {'ACCEPT','REJECT','ESCALATE'}:raise ValueError('invalid candidates')
    lower=min((c for c,s in zip(cost,status) if s!='REJECT'),default=math.inf)
    upper=min((c for c,s in zip(cost,status) if s=='ACCEPT'),default=math.inf)
    return lower,upper

"""Controlled adaptation of original R2 IDFs. Only physical step, sizing window and adaptive latching/cadence change."""
from pathlib import Path
import re
D=Path(__file__).resolve().parent
POL=('control','sham','cap4','cap6','cap8','adaptive4','adaptive6','adaptive8')
def require(x,msg):
    if not x: raise RuntimeError(msg)
def tokens(s):return [x.strip() for x in re.sub(r'![^\n]*','',s).split(',')]
def build(text,policy):
    chunks=text.split(';');counts={}
    for i,c in enumerate(chunks[:-1]):
        t=tokens(c);key=t[0].upper();name=t[1] if len(t)>1 else '';new=None
        if key=='TIMESTEP':
            require(t==['Timestep','6'],'unexpected timestep');new=['Timestep','12']
        elif key=='SIZING:PARAMETERS':
            require(t==['Sizing:Parameters','1.2','1.2','6'],'unexpected sizing');new=t[:3]+['12']
        elif policy.startswith('adaptive') and key=='ENERGYMANAGEMENTSYSTEM:PROGRAM' and name=='P6D_Latch':
            require(t[2:]==[f'SET P6D_L{j} = P6D_T{j}' for j in range(1,6)],'latch')
            new=t[:2]+['SET P6SR_Phase = @Mod TimeStepNum 2','IF P6SR_Phase == 1']+[f'SET P6SR_Half{j} = P6D_T{j}' for j in range(1,6)]+['ELSE']+[f'SET P6D_L{j} = (P6SR_Half{j} + P6D_T{j}) / 2' for j in range(1,6)]+['ENDIF']
        elif policy.startswith('adaptive') and key=='ENERGYMANAGEMENTSYSTEM:PROGRAM' and name=='P6D_Control':
            new=t[:2]+['SET P6SR_Phase = @Mod TimeStepNum 2','IF (P6SR_Phase == 0) && (P6D_EventSensor > 0.5) && (WarmupFlag == 0)']+[f'SET P6D_A{j} = P6SR_Hold{j}' for j in range(1,6)]+['ELSE']+t[2:]+['IF (P6D_EventSensor > 0.5) && (WarmupFlag == 0)']+[f'SET P6SR_Hold{j} = P6D_A{j}' for j in range(1,6)]+['ENDIF','ENDIF']
        elif policy.startswith('adaptive') and key=='ENERGYMANAGEMENTSYSTEM:PROGRAM' and name=='P6D_Init':
            new=t+[f'SET P6SR_Half{j} = 20' for j in range(1,6)]+[f'SET P6SR_Hold{j} = 0' for j in range(1,6)]
        if new:
            chunks[i]='\n'+',\n'.join(new)
            k=name if key=='ENERGYMANAGEMENTSYSTEM:PROGRAM' else key
            counts[k]=counts.get(k,0)+1
    expected={'TIMESTEP':1,'SIZING:PARAMETERS':1}
    if policy.startswith('adaptive'):expected.update(P6D_Latch=1,P6D_Control=1,P6D_Init=1)
    require(counts==expected,'unexpected changed objects '+str(counts))
    s=';'.join(chunks)
    if policy.startswith('adaptive'):
        s+='\nEnergyManagementSystem:GlobalVariable,\n'+',\n'.join([f'P6SR_Half{j}' for j in range(1,6)]+[f'P6SR_Hold{j}' for j in range(1,6)])+';\n'
    return s
if __name__=='__main__':
    for p in POL:
        src=D/f'Houston/inputs/H2/{p}.idf';dest=D/f'models5/{p}.idf'
        dest.parent.mkdir(exist_ok=True);dest.write_text(build(src.read_text(),p))

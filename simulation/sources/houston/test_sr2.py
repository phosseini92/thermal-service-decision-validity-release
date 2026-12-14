import unittest,tempfile
from collections import Counter
from decision import *
from build_models import build,tokens
from fixed_replay import replay
from run_sr2 import fixed_full
class Test(unittest.TestCase):
    def test_derivation(self):
        for p in POL:
            source=(D/f'Houston/inputs/H2/{p}.idf').read_text();target=(D/f'models5/{p}.idf').read_text()
            self.assertEqual(build(source,p),target)
            a,b=[Counter(tuple(tokens(x)) for x in s.split(';')[:-1]) for s in (source,target)]
            allowed={'TIMESTEP','SIZING:PARAMETERS'}
            if p.startswith('adaptive'):allowed|={'ENERGYMANAGEMENTSYSTEM:PROGRAM','ENERGYMANAGEMENTSYSTEM:GLOBALVARIABLE'}
            self.assertTrue(all(x[0].upper() in allowed for x in list(a-b)+list(b-a)))
    def test_cadence(self):
        for p in ('adaptive4','adaptive6','adaptive8'):
            t=(D/f'models5/{p}.idf').read_text()
            self.assertIn('@Mod TimeStepNum 2',t)
            for i in range(1,6):
                self.assertIn(f'SET P6D_A{i} = P6SR_Hold{i}',t)
                self.assertIn(f'SET P6D_L{i} = (P6SR_Half{i} + P6D_T{i}) / 2',t)
    def test_historical(self):
        old=load_prior(10)
        d,p,s,dt,f=candidates(old,10)
        a,t=selection(d,p,s,dt,f,10,'aligned','ALL_SEVEN_POLICIES_H2')
        verify_historical(a);self.assertEqual(len(a),72)
    def test_repeated_sample_only(self):
        old=load_prior(10)
        fine={k:{n:np.repeat(v,2,axis=0) if v.ndim else v for n,v in x.items()} for k,x in old.items()}
        d,p,s,dt,f=candidates(fine,5)
        a,t=selection(d,p,s,dt,f,5,'aligned','SYNTHETIC_TEST_ONLY');verify_historical(a)
        with tempfile.TemporaryDirectory() as td:
            fixed_full(fine,Path(td))
            self.assertEqual(len(read_csv(Path(td)/'R2_H2_inclusive_fixed_replay.csv')),10)
    def test_fixed_replay(self):
        with tempfile.TemporaryDirectory() as td:
            a=replay(Path(td));self.assertEqual(len(a),9)
            self.assertEqual(sum(r['aligned_status']=='THERMAL_FAIL' for r in a),3)
            self.assertEqual(sum(r['aligned_status']=='ELECTRICAL_FAIL' for r in a),5)
            self.assertEqual(sum(r['native_status']=='ELECTRICAL_FAIL' for r in a),6)
    def test_sizing_gate(self):
        with self.assertRaises(RuntimeError):size_gate([dict(key=['WaterHeater:Mixed','a','Design Size','W'],old=[1,None],new=[2,None])])
    def test_energy_alignment(self):
        z=np.zeros((N*2,5));z[0,0]=36;z[1,1]=36
        y=aligned(dict(zone=z,facility=np.ones(N*2)*3,hvac=np.ones(N*2),mean=z.mean(axis=1)),5)
        self.assertEqual(y['warm'][0],18);self.assertEqual(y['facility'].sum()/6,2160)
if __name__=='__main__':unittest.main()

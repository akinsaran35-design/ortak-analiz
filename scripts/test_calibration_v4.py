import unittest
from datetime import date,timedelta
from calibration_walkforward_v2 import walk, isotonic, dixon_coles,predict,evaluate
class Tests(unittest.TestCase):
    def test_same_day(self):
        d=date(2025,8,1); rows=[(d+timedelta(days=i),'E0','A','B',1,1) for i in range(10)]
        self.assertEqual(len(walk(rows+[(d+timedelta(days=9),'E0','A','B',5,0)])),0)
    def test_isotonic(self):
        f,b=isotonic([(0.2,1),(0.4,0),(0.8,1)]); self.assertEqual(f(.2),.5);self.assertTrue(b)
    def test_dc(self):
        h={'A':[('h',2,1)]*10,'B':[('a',1,2)]*10}; p=predict(h,'A','B');q=dixon_coles(h,'A','B');self.assertAlmostEqual(p[1],q[1]);self.assertTrue(all(0<=x<=1 for x in q))
    def test_gate(self):self.assertFalse(evaluate([])['productionApproved'])
if __name__=='__main__':unittest.main()

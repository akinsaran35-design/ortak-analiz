import math
import unittest
from datetime import date,timedelta
from score_backtest import compare,score_probability,build

class ScoreBacktestTest(unittest.TestCase):
    def test_chronological_split_and_fit_isolation(self):
        start=date(2025,1,1)
        rows=[(start+timedelta(days=i//2),1.4,1.1,i%3,(i+1)%3) for i in range(200)]
        a=compare(rows)
        self.assertEqual((a["train"],a["test"]),(140,60))
        self.assertLess(a["trainEnd"],a["testStart"])
        changed=[(d,h,x,5,4) if i>=140 else (d,h,x,hg,ag) for i,(d,h,x,hg,ag) in enumerate(rows)]
        b=compare(changed)
        self.assertEqual(a["fittedRho"],b["fittedRho"])
        self.assertNotEqual(a["poisson"]["logLoss"],b["poisson"]["logLoss"])
        self.assertEqual(b["poisson"]["top3Correct"],0)
        self.assertFalse(build({"test":rows})["liveEnabled"])
    def test_distribution(self):
        for rho in (-.15,0,.05):
            mass=sum(score_probability(4.,4.,i,j,rho) for i in range(30) for j in range(30))
            self.assertAlmostEqual(mass,1.,places=9)
    def test_insufficient(self):
        self.assertEqual(compare([])["status"],"insufficient_data")
        self.assertEqual(compare([(date(2025,1,1),1.,1.,1,1)])["status"],"insufficient_data")
if __name__=="__main__":unittest.main()

import unittest
from datetime import date,timedelta
from recent_xg_dc import compare,rates,RHOS,SCALES
from extra_league_score_audit import dc_probabilities
from score_backtest import score_probability

def rows(year):
    outcomes=((0,0),(1,0),(0,1),(1,1),(2,1),(3,0))
    return [(date(year,9,1)+timedelta(days=i),(1.,1.),(1.8,1.2),(1.4,1.1),h,a,(1.2,1.0))
            for i,(h,a) in enumerate(outcomes*4)]

class DixonXgTests(unittest.TestCase):
    def test_probability_mass_and_markets(self):
        for h,a in ((.15,.15),(.15,4.),(4.,4.),(1.3,1.1)):
            for rho in RHOS:
                grid=[(x,y,score_probability(h,a,x,y,rho)) for x in range(30) for y in range(30)]
                self.assertAlmostEqual(sum(p for x,y,p in grid),1.,places=10)
                self.assertTrue(all(p>=0 for x,y,p in grid))
                for p,q in zip(dc_probabilities(h,a,rho),(sum(p for x,y,p in grid if x+y>=2),
                    sum(p for x,y,p in grid if x+y>=3),sum(p for x,y,p in grid if x>0 and y>0))):
                    self.assertAlmostEqual(p,q,places=10)
    def test_frozen_configuration(self):
        train,test=rows(2024),rows(2025)
        result=compare(train,test,minimum=1)
        changed=compare(train,[(*r[:4],9,0,r[6]) for r in test],minimum=1)
        self.assertEqual(result["fittedConfigurations"],changed["fittedConfigurations"])
        self.assertEqual(len(result["trainingGrid"]),len(RHOS)*len(SCALES))
        self.assertEqual(result["testMatches"],len(test))
        self.assertEqual(result["marketMetrics"]["over25"]["poisson_xg"],
                         result["marketMetrics"]["over25"]["dixon_coles_xg"])
        self.assertFalse(result["productionModelValidated"])
    def test_dates_and_insufficient_data(self):
        self.assertEqual(compare([],[])["status"],"insufficient_data")
        with self.assertRaises(ValueError):compare(rows(2025),rows(2024),minimum=1)
if __name__=="__main__":unittest.main()

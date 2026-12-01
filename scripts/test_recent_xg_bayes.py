import unittest
from datetime import date,timedelta
from recent_xg_bayes import candidates,compare,distribution,markets,mass,posterior,intensity,PRIORS,WEIGHTS
from recent_xg_dc import rates
from team_strength_research import probability

def fixtures(year):
    d=date(year,8,1)
    return [(d+timedelta(days=i*7),i+1,"a","b",i%3,(i+1)%3,(1.5,1.1)) for i in range(12)]

class BayesStrengthTests(unittest.TestCase):
    def test_probability_mass_and_markets(self):
        for mean,shape in ((.15,.4),(4.,.4),(4.,20.),(1.2,None)):
            self.assertAlmostEqual(sum(mass(mean,shape,k) for k in range(1000)),1.,places=10)
        pair=((1.4,4.),(1.1,3.))
        h,a=[[mass(*p,k) for k in range(150)] for p in pair]
        grid=[(i,j,u*v) for i,u in enumerate(h) for j,v in enumerate(a)]
        for p,q in zip(markets(pair),(sum(v for i,j,v in grid if i+j>=2),
                sum(v for i,j,v in grid if i+j>=3),sum(v for i,j,v in grid if i>0 and j>0))):
            self.assertAlmostEqual(p,q,places=10)
    def test_shrinkage_and_uncertainty(self):
        p=posterior([],1.4,10)
        self.assertEqual(p,(14.,10))
        m,s=intensity(p,p,1.4)
        self.assertAlmostEqual(m,1.4)
        self.assertGreater(s,0)
        self.assertGreater(intensity(posterior([1.4]*10,1.4,10),posterior([1.4]*10,1.4,10),1.4)[1],s)
    def test_target_and_same_day_isolation(self):
        rows=fixtures(2024)
        original=candidates(rows)
        self.assertEqual(len(original),7)
        self.assertEqual(len(original[0][1]),len(PRIORS)*len(WEIGHTS))
        modified=list(rows)
        modified[-1]=(*modified[-1][:4],9,0,(9.,9.))
        changed=candidates(modified)
        self.assertEqual([x[1] for x in original],[x[1] for x in changed])
        other=(rows[-1][0],99,"a","c",8,0,(7.,.1))
        self.assertEqual(original[-1][1],candidates(rows+[other])[-1][1])
        for p,q in zip(markets(distribution(original[-1],None)),[probability(rates(original[-1][0]),i) for i in range(3)]):
            self.assertAlmostEqual(p,q)
    def test_frozen_selection(self):
        train,test=candidates(fixtures(2024)),candidates(fixtures(2025))
        result=compare(train,test,minimum=1)
        changed=[((*r[:4],9,0,r[6]),m) for r,m in test]
        self.assertEqual(result["fittedConfigurations"],compare(train,changed,minimum=1)["fittedConfigurations"])
        self.assertEqual(len(result["trainingGrid"]),12)
        self.assertEqual(result["testMatches"],7)
        self.assertFalse(result["productionModelValidated"])
        self.assertEqual(compare([],[])["status"],"insufficient_data")
        with self.assertRaises(ValueError):compare(test,train,minimum=1)
if __name__=="__main__":unittest.main()

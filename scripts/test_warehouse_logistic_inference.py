import unittest,math
from warehouse_logistic_inference import FEATURES,predict
from team_strength_research import MODELS
class FrozenTests(unittest.TestCase):
    def test_logistic_and_order(self):
        n=len(FEATURES)
        p=dict(mean=[1.]*n,scale=[1.]*n,coef=[0.]*n,intercept=0.)
        rates={m:(1.,1.) for m in reversed(MODELS)}
        self.assertEqual(predict(p,rates),.5)
        p["coef"][0]=2.
        rates[MODELS[0]]=(2.,1.)
        self.assertAlmostEqual(predict(p,rates),1/(1+math.exp(-2)))
        p["intercept"]=-1000.
        self.assertEqual(predict(p,rates),0.)
    def test_reject_invalid(self):
        n=len(FEATURES);rates={m:(1.,1.) for m in MODELS}
        p=dict(mean=[1.]*n,scale=[1.]*n,coef=[0.]*n,intercept=0.)
        for bad in (dict(p,scale=[0.]*n),dict(p,coef=[float("nan")]*n),dict(p,mean=[1.]),dict(p,intercept=float("inf"))):
            with self.assertRaises(ValueError):predict(bad,rates)
        with self.assertRaises(ValueError):predict(p,{})
        with self.assertRaises(ValueError):predict(p,dict(rates,legacy=(9.,1.)))
if __name__=="__main__":unittest.main()

import unittest
from main_ml_weight_research import select,assess,market_blend,select_market_weights,assess_market_weights
class WeightTests(unittest.TestCase):
    def test_select_tuning_only(self):
        sample=[("2025-01-01",(.5,.5,.5),(.9,.9,.9),(1,1,1))]
        self.assertEqual(select(sample)[0],1)
        self.assertEqual(select([("2025-01-01",(.5,.5,.5),(.5,.5,.5),(1,1,1))])[0],.5)
        self.assertEqual(select([("2025-01-01",(.5,.5,.5),(.5001,.5001,.5001),(1,1,1))])[0],.5)
        self.assertLess(assess(sample,1)["over15"]["tunedBlend"]["brier"],assess(sample,1)["over15"]["fixedBlend"]["brier"])
        with self.assertRaises(ValueError):select([])
    def test_market_specific_tuning_and_holdout(self):
        tune=[("2025-01-01",(.8,.7,.2),(.9,.2,.7),(1,0,1))]
        w,shared,selected=select_market_weights(tune,.5)
        self.assertEqual(w,(1,1,1))
        self.assertLess(selected,shared)
        holdout=[("2025-02-01",(.8,.7,.2),(.9,.2,.7),(1,1,0))]
        report=assess_market_weights(holdout,.5,w)
        self.assertEqual(report["over25"]["marketSpecificBlend"]["n"],1)
        self.assertGreater(report["over25"]["marketSpecificBlend"]["brier"],report["over25"]["sharedBlend"]["brier"])
        self.assertEqual(select_market_weights([("2025-01-01",(.8,.5,.5),(.8,.5,.5),(1,1,1))],.5)[0],(.5,.5,.5))
        with self.assertRaises(ValueError):select_market_weights([],.5)
    def test_market_coherence(self):
        p=market_blend((.6,.5,.4),(.95,.9,.8),(0,1,1))
        self.assertGreaterEqual(p[0],p[1])
        self.assertGreaterEqual(p[0],p[2])
        self.assertTrue(all(0<=v<=1 for v in p))
if __name__=="__main__":unittest.main()

import unittest
from main_ml_weight_research import select,assess,market_blend,select_market_weights,assess_market_weights,team_prior,team_strength_trial,total_over25,over25_distribution_trial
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
    def test_team_prior_uses_venue_and_fallback(self):
        f=dict(leagueHomeGoals=1.5,leagueAwayGoals=1.)
        for side in ("homeVenue","awayVenue"):
            f[side+"_last10_goals_sample"]=0
            f[side+"_last10_goals_for"]=None
            f[side+"_last10_goals_against"]=None
        row=dict(features=f)
        from extra_league_retraining import baseline
        for a,b in zip(team_prior(row,8),baseline(row)):
            self.assertAlmostEqual(a,b)
        f.update(homeVenue_last10_goals_sample=10,homeVenue_last10_goals_for=3.,
                 homeVenue_last10_goals_against=.5,awayVenue_last10_goals_sample=10,
                 awayVenue_last10_goals_for=.5,awayVenue_last10_goals_against=2.)
        q=team_prior(row,8)
        self.assertGreater(q[0],baseline(row)[0])
        self.assertGreaterEqual(q[0],max(q[1:]))
        row.update(date="2025-01-01",labels=dict(over15=1,over25=1,btts=0))
        pred=[(.8,.6,.4)]
        with self.assertRaises(ValueError):team_strength_trial([row],pred,[row],pred)
        result=team_strength_trial([row],pred,[dict(row,date="2025-02-01")],pred)
        self.assertEqual(result["optionsTested"],17)
        self.assertFalse(result["automaticApproval"])
        self.assertEqual(result["markets"]["over25"]["reference"]["n"],1)
    def test_distribution_selection_and_holdout(self):
        import math
        self.assertAlmostEqual(total_over25(2.5,0),1-math.exp(-2.5)*(1+2.5+2.5**2/2))
        for shape in (2,5,10,20,-10,-20,-40):
            self.assertTrue(0<total_over25(2.5,shape)<1)
        with self.assertRaises(ValueError):total_over25(10,-10)
        row=dict(date="2024-08-01",league="en.1",features=dict(leagueHomeGoals=1.5,leagueAwayGoals=1.),
                 labels=dict(over15=1,over25=1,btts=1))
        q=[(.8,.7,.6)]
        test=[dict(row,date="2025-08-01")]
        report=over25_distribution_trial([row],q,test,q)
        self.assertEqual(report["optionsTested"],40)
        self.assertEqual(report["overall"]["fixed"]["n"],1)
        self.assertFalse(report["automaticApproval"])
        changed=[dict(test[0],labels=dict(over15=0,over25=0,btts=0))]
        self.assertEqual(report["globalChoice"],over25_distribution_trial([row],q,changed,q)["globalChoice"])
        with self.assertRaises(ValueError):over25_distribution_trial([row],q,[row],q)
    def test_regularized_calibration_frozen_before_holdout(self):
        from main_ml_weight_research import calibrated_probabilities,probability_calibration_trial
        q=calibrated_probabilities((.7,.6,.55),1.25,(-.25,.25,.25))
        self.assertTrue(all(0<=v<=1 for v in q))
        self.assertGreaterEqual(q[0],max(q[1:]))
        tune=[("2025-01-01",(.9,.8,.75),(.9,.8,.75),(0,0,0))]*50
        test=[("2025-02-01",(.9,.8,.75),(.9,.8,.75),(0,0,0))]*10
        result=probability_calibration_trial(tune,test)
        self.assertLess(result["tuningCalibratedBrier"],result["tuningReferenceBrier"])
        self.assertLess(result["markets"]["over25"]["calibrated"]["brier"],result["markets"]["over25"]["reference"]["brier"])
        changed=probability_calibration_trial(tune,[(d,a,b,(1,1,1)) for d,a,b,y in test])
        self.assertEqual((result["temperature"],result["marketOffsets"]),(changed["temperature"],changed["marketOffsets"]))
        self.assertEqual(result["markets"]["btts"]["calibrated"]["n"],10)
        self.assertFalse(result["automaticApproval"])
        with self.assertRaises(ValueError):probability_calibration_trial(tune,tune)
        with self.assertRaises(ValueError):calibrated_probabilities((.5,.5,.5),0,(0,0,0))
if __name__=="__main__":unittest.main()

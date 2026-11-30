import math,unittest
from unittest.mock import patch
from verified_outcome_model_replay import remove_administrative,market_probs,replay,MODELS
class ReplayTests(unittest.TestCase):
    def test_remove_only_exact_reviewed_fixture(self):
        a=dict(league="ita.2",date="2024-08-27",home="cittadella",away="pisa",score=[1,1])
        b=dict(a,date="2024-08-28")
        self.assertEqual(remove_administrative([a,b]),([b],[a]))
        with self.assertRaises(ValueError):remove_administrative([dict(a,score=[0,3])])
    def test_market_poisson_identity(self):
        r={"features":{"leagueHomeGoals":1.5,"leagueAwayGoals":1.,
          "home_last10_goals_for":1.5,"away_last10_goals_against":1.5,
          "away_last10_goals_for":1.,"home_last10_goals_against":1.}}
        p=market_probs(r,MODELS["leaguePoisson"])
        self.assertAlmostEqual(p[0],1-math.exp(-2.5)*(1+2.5))
        self.assertAlmostEqual(p[1],1-math.exp(-2.5)*(1+2.5+2.5**2/2))
        self.assertAlmostEqual(p[2],(1-math.exp(-1.5))*(1-math.exp(-1)))
    def test_replay_uses_same_verified_rows_and_does_not_fit(self):
        removed=dict(league="ita.2",date="2024-08-27",home="cittadella",away="pisa",score=[1,1])
        r=dict(league="ita.2",date="2025-08-01",home="a",away="b",observedScore=[1,0])
        s=dict(r,date="2026-09-01")
        def audit(group,reader):return group,dict(counts={"corroborated":len(group)})
        with patch("verified_outcome_model_replay.prepare",return_value=[r,s]),patch("verified_outcome_model_replay.evaluate",return_value={}),patch("verified_outcome_model_replay.markets",return_value={}):
            result=replay([removed],auditor=audit,minimum=1)
        self.assertEqual(result["windows"]["original"]["matchedEvaluationRows"],1)
        self.assertEqual(result["windows"]["later"]["matchedEvaluationRows"],1)
        self.assertFalse(result["refitted"])
        self.assertFalse(result["productionModelValidated"])
if __name__=="__main__":unittest.main()

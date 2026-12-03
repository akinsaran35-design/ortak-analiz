import math,unittest
from unittest.mock import patch
from verified_outcome_model_replay import remove_administrative,market_probs,replay,MODELS,binary_diagnostics,markets,blended_market_probs,blended_score_evaluation,league_market_evidence
from verified_outcome_model_replay import similar_match_research,SIMILAR_FEATURES
from verified_outcome_model_replay import richer_similarity_comparison,RICH_SCALES
class ReplayTests(unittest.TestCase):
    def test_richer_similarity_requires_real_samples_and_matched_cohorts(self):
        features=dict.fromkeys(RICH_SCALES,1.0)
        features.update({key.rsplit("_",1)[0]+"_sample":5 for key in RICH_SCALES})
        def row(day,f):
            return dict(date=day,league="x",home="A",away="B",features=f,
                        labels=dict(over15=1,over25=0,btts=0))
        missing=dict(features)
        missing["home_last10_shots_for"]=None
        sparse=dict(features)
        sparse["awayVenue_last10_goals_sample"]=4
        rows=[row("2025-01-01",features),row("2025-01-02",missing),
              row("2025-01-03",sparse),row("2025-01-04",features)]
        with patch("verified_outcome_model_replay.market_probs",return_value=(.5,.5,.5)),patch("verified_outcome_model_replay.paired_date_bootstrap",return_value={}):
            d=richer_similarity_comparison(rows,k=1)
        self.assertEqual(d["excludedMissingOrSparse"],2)
        self.assertEqual(d["completeFeatureRows"],2)
        self.assertEqual(d["matchedGoalOnly"]["matched"],1)
        self.assertEqual(d["matchedRicher"]["matched"],1)
        self.assertFalse(d["xgIncluded"])
        self.assertFalse(d["productionModelValidated"])

    def test_similar_matches_exclude_same_day_future_and_other_leagues(self):
        def row(day,league,home,y):
            return dict(date=day,league=league,home=home,away="B",features=dict.fromkeys(SIMILAR_FEATURES,1.0),
                        labels=dict(over15=y,over25=y,btts=y))
        rows=[row("2025-01-01","x","A",1),row("2025-01-01","x","C",0),row("2025-01-01","y","A",0),row("2025-01-02","x","A",1)]
        with patch("verified_outcome_model_replay.market_probs",return_value=(.5,.5,.5)),patch("verified_outcome_model_replay.paired_date_bootstrap",return_value={}):
            d=similar_match_research(rows,k=2)
        self.assertEqual(d["matched"],1)
        self.assertEqual(d["insufficientHistory"],3)
        self.assertAlmostEqual(d["markets"]["over15"]["brier"],.25)
        self.assertFalse(d["productionModelValidated"])

    def test_binary_diagnostics_exposes_majority_and_calibration(self):
        d=binary_diagnostics([.8,.7,.9,.6],[1,1,1,0])
        self.assertEqual(d["retrospectiveMajorityAccuracyPct"],75)
        self.assertEqual(d["balancedAccuracyPct"],50)
        self.assertEqual(d["confusion"],dict(tp=3,tn=0,fp=1,fn=0))
        self.assertTrue(d["retrospectiveMajorityIsNotForecast"])
        self.assertEqual(sum(b["matches"] for b in d["calibrationBins"]),4)
        self.assertAlmostEqual(d["observedPositiveRate"],.75)
    def test_hit_rates_are_not_overall_accuracy(self):
        d=binary_diagnostics([.8,.7,.4,.3],[1,0,0,0])
        self.assertEqual(d['positivePredictions'],2)
        self.assertEqual(d['negativePredictions'],2)
        self.assertEqual(d['positiveHitRatePct'],50)
        self.assertEqual(d['negativeHitRatePct'],100)
        self.assertIsNone(binary_diagnostics([.4],[0])['positiveHitRatePct'])
        self.assertIsNone(binary_diagnostics([.5],[1])['negativeHitRatePct'])
    def test_fixed_threshold_coverage_and_empty_selection(self):
        d=binary_diagnostics([.9,.8,.7,.4],[1,0,1,0])
        rows=d["fixedPositiveThresholds"]
        self.assertEqual([r["selected"] for r in rows],[3,3,3,2,1])
        self.assertEqual(rows[3]["coveragePct"],50)
        self.assertEqual(rows[3]["hitRatePct"],50)
        self.assertEqual(rows[4]["hitRatePct"],100)
        self.assertLess(rows[4]["wilsonLowerPct"],25)
        self.assertAlmostEqual(rows[4]["wilsonUpperPct"],100)
        self.assertIsNone(binary_diagnostics([.4],[0])["fixedPositiveThresholds"][-1]["wilsonLowerPct"])
        self.assertIsNone(binary_diagnostics([.4],[0])["fixedPositiveThresholds"][-1]["hitRatePct"])
        self.assertFalse(d["thresholdsSelectedOnHoldout"])
    def test_binary_diagnostics_boundaries_and_invalid_values(self):
        d=binary_diagnostics([0,.5,1],[0,1,1])
        self.assertEqual(d["balancedAccuracyPct"],100)
        self.assertEqual(d["calibrationBins"][-1]["upper"],1)
        self.assertIsNone(binary_diagnostics([.8],[1])["balancedAccuracyPct"])
        for p,y in (([],[]),([.5],[1,0]),([float("nan")],[1]),([1.1],[1]),([.5],[2])):
            with self.assertRaises(ValueError):binary_diagnostics(p,y)
    def test_remove_only_exact_reviewed_fixture(self):
        a=dict(league="ita.2",date="2024-08-27",home="cittadella",away="pisa",score=[1,1])
        b=dict(a,date="2024-08-28")
        self.assertEqual(remove_administrative([a,b]),([b],[a]))
        with self.assertRaises(ValueError):remove_administrative([dict(a,score=[0,3])])
    def test_baseline_comparison_same_rows(self):
        rows=[dict(date="2025-01-01",labels=dict(over15=1,over25=0,btts=1))]
        with patch("verified_outcome_model_replay.market_probs",side_effect=[(.8,.3,.7),(.6,.4,.5)]),patch("verified_outcome_model_replay.paired_date_bootstrap",return_value={}):
            result=markets(rows,"candidate","baseline")
        self.assertAlmostEqual(result["over15"]["baselineBrier"],.16)
        self.assertAlmostEqual(result["over15"]["brier"],.04)
        self.assertEqual(result["over15"]["baselineAccuracyPct"],100)
    def test_fixed_blend_is_equal_weight_and_preserves_nested_totals(self):
        with patch("verified_outcome_model_replay.market_probs",side_effect=[(.9,.7,.6),(.7,.3,.4)]):
            p=blended_market_probs({},"candidate","baseline")
        for actual,expected in zip(p,(.8,.5,.5)):
            self.assertAlmostEqual(actual,expected)
        self.assertGreaterEqual(p[0],p[1])
    def test_score_blend_ranks_mixture_not_average_ranks(self):
        rows=[dict(date="2025-01-01",observedScore=[1,0])]
        def mass(r,m,i,j):
            return ({(0,0):.6,(1,0):.4} if m=="a" else {(1,0):.8,(0,1):.2}).get((i,j),0)
        with patch("verified_outcome_model_replay.prob",side_effect=mass),patch("verified_outcome_model_replay.paired_date_bootstrap",return_value={}):
            d=blended_score_evaluation(rows,"a","b")
        self.assertEqual(d["top1Rate"],100)
        self.assertAlmostEqual(d["logLoss"],-math.log(.6))
    def test_league_evidence_requires_minimum_without_pooling(self):
        rows=[dict(league="a"),dict(league="a"),dict(league="b")]
        with patch("verified_outcome_model_replay.markets",return_value={"test":1}) as m:
            result=league_market_evidence(rows,"candidate","baseline",minimum=2)
        self.assertEqual(result["a"]["status"],"evaluated")
        self.assertEqual(result["b"]["status"],"insufficient_data")
        self.assertIsNone(result["b"]["markets"])
        m.assert_called_once_with(rows[:2],"candidate","baseline",blend=True)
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
        r=dict(league="ita.2",date="2025-08-01",home="a",away="b",observedScore=[1,0],features=dict.fromkeys(SIMILAR_FEATURES,1.0),labels=dict(over15=0,over25=0,btts=0))
        s=dict(r,date="2026-09-01")
        def audit(group,reader):return group,dict(counts={"corroborated":len(group)})
        with patch("verified_outcome_model_replay.prepare",return_value=[r,s]),patch("verified_outcome_model_replay.evaluate",return_value={}),patch("verified_outcome_model_replay.markets",return_value={}),patch("verified_outcome_model_replay.blended_score_evaluation",return_value={}):
            result=replay([removed],auditor=audit,minimum=1)
        self.assertEqual(result["windows"]["original"]["matchedEvaluationRows"],1)
        self.assertEqual(result["windows"]["later"]["matchedEvaluationRows"],1)
        self.assertEqual(result["windows"]["original"]["similarMatchResearch"]["matched"],0)
        self.assertEqual(result["windows"]["later"]["similarMatchResearch"]["insufficientHistory"],1)
        self.assertFalse(result["refitted"])
        self.assertFalse(result["productionModelValidated"])
if __name__=="__main__":unittest.main()

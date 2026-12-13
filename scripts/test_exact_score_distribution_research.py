import unittest
from exact_score_distribution_research import bivariate_score,compare,rates,negative_binomial_mass,coverage_calibration,evaluate,venue_rates
from score_backtest import score_probability

class DistributionTests(unittest.TestCase):
    def test_mass_and_independent_limit(self):
        for f in (0.,.1,.2):
            self.assertAlmostEqual(sum(bivariate_score(1.5,1.2,i,j,f) for i in range(20) for j in range(20)),1.,places=9)
        self.assertAlmostEqual(bivariate_score(1.5,1.2,2,1,0),score_probability(1.5,1.2,2,1,0))
    def test_negative_binomial_mass_and_moments(self):
        for mean in (.15,1.5,4.):
            for alpha in (0.,.05,.2,.4):
                p=[negative_binomial_mass(mean,k,alpha) for k in range(150)]
                self.assertAlmostEqual(sum(p),1.,places=9)
                self.assertAlmostEqual(sum(k*v for k,v in enumerate(p)),mean,places=8)
                self.assertAlmostEqual(sum((k-mean)**2*v for k,v in enumerate(p)),mean+alpha*mean**2,places=7)
        self.assertEqual(negative_binomial_mass(0.,0,.2),1.)
        self.assertEqual(negative_binomial_mass(0.,1,.2),0.)
        self.assertAlmostEqual(negative_binomial_mass(1.5,2,0.)*negative_binomial_mass(1.2,1,0.),
                               score_probability(1.5,1.2,2,1,0.))
        with self.assertRaises(ValueError):negative_binomial_mass(1.,0,-.1)
    def test_prior_rate_blend(self):
        r={"features":{"leagueHomeGoals":1.5,"leagueAwayGoals":1.,"home_last10_goals_for":2.,
           "away_last10_goals_against":2.,"away_last10_goals_for":.5,"home_last10_goals_against":.5}}
        self.assertEqual(rates(r,0),(1.5,1.))
        self.assertEqual(rates(r,1),(2.,.5))
    def test_venue_shrinkage_and_empty_history(self):
        f={"leagueHomeGoals":1.5,"leagueAwayGoals":1.}
        r={"features":f}
        self.assertEqual(venue_rates(r,1.),(1.5,1.))
        f.update(homeVenue_last10_goals_sample=5,homeVenue_last10_goals_for=2.5,
                 homeVenue_last10_goals_against=.5,awayVenue_last10_goals_sample=5,
                 awayVenue_last10_goals_for=.5,awayVenue_last10_goals_against=2.5)
        self.assertEqual(venue_rates(r,0.),(1.5,1.))
        h,a=venue_rates(r,1.)
        self.assertAlmostEqual(h,4/1.5)
        self.assertAlmostEqual(a,.75*.75)
        f["homeVenue_last10_goals_sample"]=0
        self.assertAlmostEqual(venue_rates(r,1.)[0],2.)
    def test_score_coverage_calibration(self):
        r=coverage_calibration([(.1,0),(.1,1),(.7,1)])
        self.assertEqual(r["matches"],3)
        self.assertEqual(r["bins"][0]["matches"],2)
        self.assertAlmostEqual(r["bins"][0]["observedFrequency"],.5)
        self.assertAlmostEqual(r["brier"],(.01+.81+.09)/3)
        self.assertIsNone(coverage_calibration([])["brier"])
        f={"leagueHomeGoals":1.5,"leagueAwayGoals":1.,"home_last10_goals_for":2.,
           "away_last10_goals_against":2.,"away_last10_goals_for":.5,"home_last10_goals_against":.5}
        row={"date":"2026-01-01","features":f,"observedScore":[1,0]}
        model=("poisson",0.,0.)
        result=evaluate([row],model,model)
        self.assertEqual(result["top3Calibration"]["matches"],1)
        self.assertEqual(result["top2Calibration"]["matches"],1)
        self.assertLessEqual(result["top1Hits"],result["top2Hits"])
        self.assertLessEqual(result["top2Hits"],result["top3Hits"])
        self.assertEqual(result["top2Rate"],100*result["top2Hits"]/result["matches"])
        self.assertEqual(result["top1Hits"],1)
        self.assertEqual(result["top2Hits"],1)
        self.assertEqual(result["pairedTop3HitRateImprovement"]["meanImprovement"],0.)
    def test_enriched_rates_missing_shots_and_elo_direction(self):
        from exact_score_distribution_research import enriched_rates
        f={"leagueHomeGoals":1.5,"leagueAwayGoals":1.2,
           "home_last10_goals_for":1.5,"away_last10_goals_against":1.5,
           "away_last10_goals_for":1.2,"home_last10_goals_against":1.2}
        r={"features":f}
        neutral=enriched_rates(r,.5)
        self.assertEqual(neutral,enriched_rates(r,.5,True))
        f["eloGap"]=200
        strong=enriched_rates(r,.5)
        self.assertGreater(strong[0],neutral[0])
        self.assertLess(strong[1],neutral[1])
        f.update(home_last10_shotsOnTarget_for=8,away_last10_shotsOnTarget_against=8,
                 home_last10_shotsOnTarget_sample=10,away_last10_shotsOnTarget_sample=10)
        self.assertGreater(enriched_rates(r,.5,True)[0],strong[0])
        f["home_last10_shotsOnTarget_sample"]=1
        self.assertEqual(enriched_rates(r,.5,True),strong)

    def test_elo_same_day_outcomes_do_not_leak(self):
        from unittest.mock import patch
        from exact_score_distribution_research import prepare
        rows=[dict(league="L",date="2026-01-01",home="A",away="B",score=[3,0],verification="single_source_only"),
              dict(league="L",date="2026-01-01",home="A",away="C",score=[0,1],verification="single_source_only"),
              dict(league="L",date="2026-01-02",home="A",away="B",score=[0,0],verification="single_source_only")]
        targets=[dict(league=x["league"],date=x["date"],home=x["home"],away=x["away"],features={}) for x in rows]
        with patch("exact_score_distribution_research.feature_rows",return_value=targets),patch("extra_league_training_inventory.deduplicate",return_value=(rows,0,0)):
            out=prepare(rows)
        self.assertEqual(out[0]["features"]["eloGap"],0)
        self.assertEqual(out[1]["features"]["eloGap"],0)
        self.assertGreater(out[2]["features"]["eloGap"],0)

    def test_no_approval(self):
        r=compare([])
        self.assertEqual(r["status"],"insufficient_data")
        self.assertFalse(r["productionModelValidated"])
        self.assertFalse(r["independentValidation"])

if __name__=="__main__":unittest.main()

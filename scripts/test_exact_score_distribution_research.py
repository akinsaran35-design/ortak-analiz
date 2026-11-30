import unittest
from exact_score_distribution_research import bivariate_score,compare,rates,negative_binomial_mass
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
    def test_no_approval(self):
        r=compare([])
        self.assertEqual(r["status"],"insufficient_data")
        self.assertFalse(r["productionModelValidated"])
        self.assertFalse(r["independentValidation"])

if __name__=="__main__":unittest.main()

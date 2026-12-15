import unittest
from cup_domestic_strength import evaluate, DomesticHistory, CUPS

def row(i,day,h="10",a="20",hg=2,ag=1):
    return (str(i),day,h,a,hg,ag)
class CupTest(unittest.TestCase):
    def setUp(self):
        self.train=[row(i,"2024-08-01") for i in range(1,31)]
        self.dom=[row(i,"2025-07-01") for i in range(100,130)]
    def test_domestic_history_prior_only(self):
        test=[row(90,"2025-07-01"),row(91,"2025-07-02")]
        r=evaluate({"eng.1":self.dom},self.train,test,("eng.1",))
        self.assertEqual(r["tested"],1)
        self.assertEqual(r["counts"]["domestic_history_missing"],1)
        self.assertEqual(r["counts"]["same_division"],1)
        self.assertFalse(r["productionEnabled"])
    def test_ambiguous_membership(self):
        h=DomesticHistory()
        for r in self.dom:
            h.add("eng.1",r);h.add("eng.2",r)
        self.assertIsNone(h.factors("10","home",("eng.1","eng.2")))
    def test_duplicate_and_cross_source(self):
        with self.assertRaises(ValueError):
            evaluate({"eng.1":self.dom,"eng.2":self.dom},self.train,[row(90,"2025-07-02")],("eng.1","eng.2"))
        with self.assertRaises(ValueError):
            evaluate({"eng.1":self.dom},self.train,[row(100,"2025-07-02")],("eng.1",))
    def test_cross_division_separate(self):
        other=[row(i,"2025-07-01","30","40") for i in range(200,230)]
        r=evaluate({"eng.1":self.dom,"eng.2":other},self.train,[row(90,"2025-07-02","10","40")],("eng.1","eng.2"))
        self.assertEqual(r["counts"]["cross_division"],1)
        self.assertEqual(r["comparisons"]["cross_division"]["over15"]["matches"],1)
    def test_exclude_unconfigured_leagues(self):
        r=evaluate({"eng.1":self.dom},self.train,[row(90,"2025-07-02")],("esp.1",))
        self.assertEqual(r["tested"],0)
    def test_expanded_sources_only_for_uefa(self):
        self.assertIn("bel.1",CUPS["uefa.champions"])
        self.assertIn("sco.1",CUPS["uefa.europa"])
        self.assertNotIn("bel.1",CUPS["eng.fa"])
        self.assertEqual(set(CUPS["por.taca.portugal"]),{"por.1","por.2"})
if __name__=="__main__":unittest.main()

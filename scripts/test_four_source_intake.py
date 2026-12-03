import unittest
from four_source_intake import observation,summarize,xgmind
class IntakeTest(unittest.TestCase):
    def test_missing_not_zero(self):
        a=observation("x","1","2026-01-01","A","B","",0)
        self.assertIsNone(a["xgHome"])
        self.assertEqual(a["xgAway"],0)
        self.assertEqual(summarize([a])["pairedXg"],0)
        with self.assertRaises(ValueError):summarize([a,a])
    def test_invalid(self):
        for v in ("nan",-1,True):
            with self.assertRaises(ValueError):observation("x","1","2026-01-01","A","B",v,1)
    def test_csv(self):
        raw=b"match_id,match_date,home_team,away_team,xg_home,xg_away\n1,2026-01-01,A,B,1.5,0.4\n"
        self.assertEqual(summarize(xgmind(lambda url:raw))["pairedXg"],1)
if __name__=="__main__":unittest.main()

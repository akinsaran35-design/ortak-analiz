import unittest
from xgmind_understat_comparison import compare,index_understat,index_xgmind
class ComparisonTests(unittest.TestCase):
    def test_score_and_model_difference(self):
        k=("en.1","2026-01-01","arsenal","chelsea")
        a={k:[([2,1],(1.5,0.5))]}
        b={k:[([2,1],(1.0,0.5))]}
        r=compare(a,b)
        self.assertEqual(r["scoreMatched"],1)
        self.assertEqual(r["meanAbsoluteDifference"],.25)
        self.assertEqual(r["independentlyVerifiedXg"],0)
        b[k]=[([1,1],(1.0,0.5))]
        self.assertEqual(compare(a,b)["scoreConflict"],1)
        b[k]*=2
        self.assertEqual(compare(a,b)["ambiguous"],1)
    def test_flagged_or_missing_xg_excluded(self):
        raw=("date,home,away,score,home_published_xg,away_published_xg,totals_unreliable\n"
             "2026-01-01,Arsenal,Chelsea,2-1,1.5,0.5,false\n"
             "2026-01-02,Arsenal,Chelsea,2-1,1.5,0.5,true\n"
             "2026-01-03,Arsenal,Chelsea,2-1,,0.5,false\n").encode()
        self.assertEqual(len(index_understat(raw,"en.1")),1)
    def test_missing_original_xg_not_indexed(self):
        raw=("match_id,league,match_date,home_team,away_team,home_score,away_score,xg_home,xg_away\n"
             "1,Premier League,2026-01-01,Arsenal,Chelsea,2,1,,0.5\n"
             "2,Premier League,2026-01-02,Arsenal,Chelsea,2,1,1.5,0.5\n").encode()
        self.assertEqual(len(index_xgmind(raw)),1)
        k=("en.1","2026-01-02","arsenal","chelsea")
        self.assertEqual(compare({k:[([2,1],(1.5,0.5))]},{k:[]})["unmatched"],1)
if __name__=="__main__":unittest.main()

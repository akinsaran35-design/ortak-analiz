import unittest
from datetime import date
from xg_score_reconciliation import parse_xg,parse_scores,reconcile
from collections import defaultdict

HEADER="match_id,match_date,league,home_team,away_team,home_score,away_score,xg_home,xg_away\n"
class ReconcileTests(unittest.TestCase):
    def test_exact_date_score_and_duplicate(self):
        today=date(2026,11,30)
        raw=HEADER+"1,2026-11-01,Premier League,A,B,2,1,1.2,0.8\n2,2026-11-02,Premier League,A,B,0,0,0,0.5\n3,2026-11-03,Premier League,A,B,1,1,1,1\n4,2026-11-04,Premier League,A,B,1,1,1,1\n5,2026-11-30,Premier League,A,B,1,1,1,1\n"
        x=parse_xg(raw.encode(),today)
        scores=parse_scores(b"Date,HomeTeam,AwayTeam,FTHG,FTAG\n01/11/2026,A,B,2,1\n02/11/2026,A,B,1,0\n03/11/2026,A,B,1,1\n03/11/2026,A,B,1,1\n","Premier League",today)
        r=reconcile(x,scores)["Premier League"]
        self.assertEqual(r["scoreMatched"],1)
        self.assertEqual(r["scoreConflict"],1)
        self.assertEqual(r["ambiguous"],1)
        self.assertEqual(r["unmatched"],1)
    def test_no_fuzzy_matching(self):
        r=reconcile({("L","2026-01-01","a","b"):((1,0),(1.,.5))},{("L","2026-01-02","a","b"):[(1,0)]})
        self.assertEqual(r["L"]["unmatched"],1)

if __name__=="__main__":
    unittest.main()

import unittest
from datetime import date
from xgmind_source_audit import audit,crosscheck
HEADER="match_id,match_date,league,home_team,away_team,home_score,away_score,xg_home,xg_away,data_provider\n"
class AuditTests(unittest.TestCase):
    def test_pairs_and_rejections(self):
        rows=["1,2026-11-01,Premier League,A,B,2,1,1.5,0.8,x",
              "2,2026-11-02,Premier League,B,A,0,0,,0,x",
              "3,2026-11-03,Premier League,A,C,1,0,nan,0,x",
              "4,2026-12-01,Premier League,C,A,1,0,1,0,x",
              "5,2026-11-04,Premier League,A,D,1,0,1,0,x",
              "6,2026-11-04,Premier League,A,D,1,0,1,0,x"]
        r=audit((HEADER+"\n".join(rows)).encode(),date(2026,11,30))
        self.assertEqual(r["validFixtures"],3)
        self.assertEqual(r["reportedXgPairs"],1)
        self.assertEqual(r["rejected"],{"invalid_fixture":1,"duplicate_identity":2})
        self.assertEqual(r["leagues"]["Premier League"]["missingXgPair"],1)
        self.assertEqual(r["leagues"]["Premier League"]["invalidXgPair"],1)
        self.assertFalse(r["usedForTraining"])
        self.assertEqual(r["independentlyVerifiedXg"],0)
    def test_zero_is_valid(self):
        r=audit((HEADER+"1,2026-11-01,Premier League,A,B,0,0,0,0,x").encode(),date(2026,11,30))
        self.assertEqual(r["reportedXgPairs"],1)
    def test_bad_schema(self):
        with self.assertRaises(ValueError):audit(b"a,b\n1,2",date(2026,11,30))
    def test_score_agreement_not_xg_verification(self):
        rows=["1,2026-11-01,Premier League,Arsenal,Chelsea,2,1,1.5,0.8,x",
              "2,2026-11-02,Premier League,Chelsea,Arsenal,0,0,1,0,x",
              "3,2026-11-03,Premier League,Arsenal,Chelsea,1,0,1,0,x"]
        history=[dict(league="en.1",date="2026-11-01",home="Arsenal",away="Chelsea",score=[2,1]),
                 dict(league="en.1",date="2026-11-02",home="Chelsea",away="Arsenal",score=[1,0])]
        r=crosscheck((HEADER+"\n".join(rows)).encode(),history,date(2026,11,30))
        self.assertEqual(r["scoreAgreed"],1)
        self.assertEqual(r["scoreConflict"],1)
        self.assertEqual(r["unmatched"],1)
        self.assertEqual(r["xgRowsWithScoreAgreement"],1)
        self.assertEqual(r["independentlyVerifiedXg"],0)
        self.assertFalse(r["usedForTraining"])
if __name__=="__main__":unittest.main()

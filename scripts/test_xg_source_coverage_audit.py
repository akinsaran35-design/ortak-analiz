import unittest
from datetime import date
from xg_source_coverage_audit import audit

HEADER="match_id,match_date,league,home_team,away_team,home_score,away_score,xg_home,xg_away\n"
class AuditTests(unittest.TestCase):
    def test_missing_zero_future_and_duplicates(self):
        rows=["1,2025-01-01,L,A,B,1,0,0,0.8",
              "2,2025-01-02,L,A,B,0,0,,0.3",
              "3,2025-01-03,L,A,B,0,0,nan,0.2",
              "4,2025-01-04,L,A,B,0,0,1,1",
              "5,2025-01-04,L,A,B,0,0,1,1",
              "6,2026-11-30,L,A,B,0,0,1,1"]
        r=audit((HEADER+"\n".join(rows)).encode(),date(2026,11,30))
        self.assertEqual(r["eligibleMatches"],1)
        self.assertEqual(r["leagues"]["L"]["completed"],3)
        self.assertEqual(r["counts"]["ambiguous_identity"],2)
        self.assertFalse(r["usedForTraining"])
        self.assertFalse(r["providerValuesIndependentlyVerified"])
    def test_schema(self):
        with self.assertRaises(ValueError):
            audit(b"a,b\n1,2",date(2026,11,30))

if __name__=="__main__":
    unittest.main()

import unittest
from calibration import report, market_calibration
class Tests(unittest.TestCase):
    def test_empty(self):
        self.assertIsNone(report({})["brier"])
    def test_verified(self):
        r={"candidate":0.8,"result":[2,1],"modelVersion":"4.4","recordedAt":"2026-01-01T12:00:00+03:00","date":"2026-01-02","league":"x","home":"a","away":"b"}
        x=report({"a":r,"duplicate":r,"pending":dict(r,result=None),"late":dict(r,recordedAt="2026-01-02T00:00:00+03:00")})
        self.assertEqual(x["tested"],1)
        self.assertAlmostEqual(x["brier"],0.04)
        self.assertAlmostEqual(x["ece"],0.2)
        self.assertFalse(x["realBettingEnabled"])
    def test_market_chronology(self):
        records={}
        for i in range(1,11):
            day=f"2026-01-{i+1:02d}"
            records[str(i)]={"date":day,"league":"x","home":str(i),"away":"b","recordedAt":"2026-01-01T00:00:00+00:00","settledAt":day+"T23:00:00+00:00","resultSources":["a","b"],"result":[2,1],"modelVersion":"4.4","candidate":0.6,"prospectiveMarkets":{"KG Var":{"candidate":0.6},"1.5 Üst":{"candidate":0.8}}}
        result=market_calibration(records)
        for r in result.values():
            self.assertEqual(r["train"],7)
            self.assertEqual(r["holdout"],3)
            self.assertFalse(r["productionApproved"])
            self.assertLess(r["calibrated"]["brier"],r["raw"]["brier"])
if __name__=="__main__":
    unittest.main()

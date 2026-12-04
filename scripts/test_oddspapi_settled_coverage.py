import unittest
from datetime import datetime, timezone, timedelta
from oddspapi_settled_coverage import fixture_inventory, history_coverage, run

NOW=datetime(2026,12,4,tzinfo=timezone.utc)
START=NOW-timedelta(days=1)
ROW={"fixtureId":"sample","sportId":10,"statusId":2,"hasOdds":True,"startTime":START.isoformat(),"categorySlug":"example"}

class CoverageTests(unittest.TestCase):
    def test_disabled(self):
        self.assertEqual(run("key",False,lambda req:self.fail("network"))["status"],"disabled")
    def test_inventory(self):
        self.assertEqual(len(fixture_inventory([ROW],START,NOW)),1)
    def test_duplicate(self):
        with self.assertRaises(ValueError):
            fixture_inventory([ROW,ROW],START,NOW)
    def test_unsettled(self):
        with self.assertRaises(ValueError):
            fixture_inventory([dict(ROW,statusId=0)],START,NOW)
    def test_wrong_fixture(self):
        with self.assertRaises(ValueError):
            history_coverage({"fixtureId":"wrong"},"sample",START)
    def test_empty_history(self):
        self.assertEqual(history_coverage({"fixtureId":"sample","bookmakers":{}},"sample",START)["prematchActiveTimestamps"],0)
    def test_active_prematch_only(self):
        rows=[{"createdAt":(START+timedelta(seconds=s)).isoformat(),"price":2.0,"active":a} for s,a in [(-1,True),(-2,False),(1,True)]]
        data={"fixtureId":"sample","bookmakers":{"pinnacle":{"markets":{"101":{"outcomes":{"101":{"players":{"0":rows}}}}}}}}
        self.assertEqual(history_coverage(data,"sample",START)["prematchActiveTimestamps"],1)

if __name__ == "__main__":
    unittest.main()

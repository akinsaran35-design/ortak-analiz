import unittest
from datetime import datetime,timedelta,timezone
from oddspapi_prematch_batch import inventory,summarize,run

NOW=datetime(2026,12,4,tzinfo=timezone.utc)
END=NOW+timedelta(hours=12)
START=NOW+timedelta(hours=1)
FIX={"fixtureId":"f","sportId":10,"statusId":0,"hasOdds":True,"tournamentId":12,"startTime":START.isoformat()}

def board(**updates):
    price={"active":True,"price":1.8,"changedAt":NOW.isoformat()}
    price.update(updates)
    return dict(FIX,bookmakerOdds={"book":{"bookmakerIsActive":True,"suspended":False,
        "markets":{"1":{"marketActive":True,"outcomes":{"1":{"players":{"0":price}}}}}}})

class BatchTests(unittest.TestCase):
    def test_disabled(self):
        self.assertEqual(run("key",False,lambda req:self.fail("network"))["status"],"disabled")
    def test_no_key(self):
        self.assertEqual(run("",True,lambda req:self.fail("network"))["status"],"account_guard_blocked")
    def test_inventory(self):
        self.assertEqual(inventory([FIX,dict(FIX,statusId=1)],NOW,END),{"f":(12,START)})
    def test_valid_batch(self):
        result=summarize([board()],{"f":(12,START)},NOW,END)
        self.assertEqual(result["activeStandardPrices"],1)
        self.assertIsNone(result["independentBookmakers"])
        self.assertFalse(result["movementVerified"])
    def test_future_timestamp(self):
        self.assertEqual(summarize(board(changedAt=START.isoformat()),{"f":(12,START)},NOW,END)["activeStandardPrices"],0)
    def test_duplicate(self):
        with self.assertRaises(ValueError):
            summarize([board(),board()],{"f":(12,START)},NOW,END)
    def test_wrong_fixture(self):
        self.assertEqual(summarize(board(),{"other":(12,START)},NOW,END)["matchedFixtures"],0)
    def test_guarded_two_requests(self):
        def read(req):
            if "/account?" in req.full_url:
                return {"current_subscription_id":"a","subscriptions":[{"subscription_id":"a","is_active":True,"price":0,"request_limit":250,"request_count":0}]}
            return [FIX]
        def batch(req):
            from urllib.parse import parse_qs, urlsplit
            q=parse_qs(urlsplit(req.full_url).query)
            self.assertEqual(urlsplit(req.full_url).path,"/v4/odds")
            self.assertEqual(q["fixtureId"],["f"])
            self.assertNotIn("bookmakers",q)
            self.assertNotIn("tournamentIds",q)
            return board()
        report=run("key",True,read,batch,lambda:NOW)
        self.assertEqual(report["quotaChargedCallsAttempted"],2)
        self.assertEqual(report["coverage"]["fixturesWithValidPrices"],1)
        self.assertEqual(report["status"],"direct_coverage_received")
        self.assertEqual(report["fixturesQueried"],1)
        self.assertEqual(report["tournamentsQueried"],0)

if __name__=="__main__":
    unittest.main()

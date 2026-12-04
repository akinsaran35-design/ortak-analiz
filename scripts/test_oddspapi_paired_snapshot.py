import unittest
from datetime import datetime, timedelta, timezone
from oddspapi_paired_snapshot import compare, snapshot, run

T=datetime(2026,12,4,tzinfo=timezone.utc)
T2=T+timedelta(seconds=60)
K=T+timedelta(hours=1)
KEY=("a","m","o")
class PairTests(unittest.TestCase):
    def test_directions_and_missingness(self):
        a={KEY:(2,T),("b","m","o"):(1.5,T),("c","m","o"):(2,T)}
        b={KEY:(1.8,T2),("b","m","o"):(2,T2),("d","m","o"):(1.7,T2)}
        r=compare(a,b,T,T2)
        self.assertEqual((r["paired"],r["decreased"],r["increased"],r["added"],r["removed"]),(2,1,1,1,1))
    def test_same_timestamp_price_conflict(self):
        self.assertEqual(compare({KEY:(2,T)},{KEY:(1.5,T)},T,T2)["inconsistent"],1)
    def test_timestamp_regression(self):
        self.assertEqual(compare({KEY:(2,T)},{KEY:(2,T-timedelta(seconds=1))},T,T2)["inconsistent"],1)
    def test_stable_not_movement(self):
        r=compare({KEY:(2,T)},{KEY:(2,T2)},T,T2)
        self.assertEqual((r["unchanged"],r["decreased"],r["increased"],r["refreshedSamePrice"]),(1,0,0,1))
    def test_aggregate_magnitude(self):
        r=compare({KEY:(2,T)},{KEY:(1.8,T2)},T,T2)
        self.assertEqual(r["medianAbsoluteChangePct"],10)
        self.assertEqual(r["changedSharePct"],100)
    def test_missing_valid_pairs(self):
        r=compare({KEY:(2,T)},{KEY:(1.8,T)},T,T2)
        self.assertEqual(r["validPairs"],0)
        self.assertIsNone(r["changedSharePct"])
    def test_unsupported_interval(self):
        with self.assertRaises(ValueError):
            run("key",False,interval_minutes=5)
    def test_disabled(self):
        self.assertEqual(run("key",False,lambda req:self.fail("network"))["status"],"disabled")
    def test_wrong_fixture(self):
        with self.assertRaises(ValueError):
            snapshot({"fixtureId":"wrong"},"f",(12,K),T,K+timedelta(hours=1))
    def test_no_key(self):
        self.assertEqual(run("",True,lambda req:self.fail("network"))["status"],"account_guard_blocked")
    def test_two_observation_integration(self):
        fixture={"fixtureId":"f","sportId":10,"statusId":0,"hasOdds":True,"tournamentId":12,"startTime":K.isoformat()}
        now=[T]
        def reader(req):
            if "/account?" in req.full_url:
                return {"current_subscription_id":"a","subscriptions":[{"subscription_id":"a","is_active":True,"price":0,"request_limit":250,"request_count":0}]}
            return [fixture]
        def board(req):
            price={"active":True,"price":2 if now[0]==T else 1.8,"changedAt":now[0].isoformat()}
            return dict(fixture,bookmakerOdds={"a":{"bookmakerIsActive":True,"suspended":False,"markets":{"m":{"marketActive":True,"outcomes":{"o":{"players":{"0":price}}}}}}})
        def sleep(seconds):
            now[0]+=timedelta(seconds=seconds)
        r=run("key",True,reader,board,lambda:now[0],sleep,interval_minutes=15)
        self.assertEqual(r["intervalSeconds"],900)
        self.assertEqual(r["requestedIntervalMinutes"],15)
        self.assertEqual(r["status"],"paired_observations_received")
        self.assertEqual(r["quotaCallsAttempted"],3)
        self.assertEqual(r["coverage"]["decreased"],1)

if __name__=="__main__":
    unittest.main()

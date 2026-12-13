import unittest
from copy import deepcopy
from datetime import datetime,timedelta,timezone
from oddspapi_multifixture_freshness import select_distinct,freshness,run,reconcile
T=datetime(2026,12,4,tzinfo=timezone.utc)
K=T+timedelta(hours=2)
KEY=("a","m","o")

def payload(raw):
    return {"bookmakerOdds":{"a":{"markets":{"m":{"outcomes":{"o":{"players":{"0":{"bookmakerChangedAt":raw}}}}}}}}}

class AuditTests(unittest.TestCase):
    def test_distinct_tournaments(self):
        self.assertEqual(set(select_distinct({"a":(1,K),"b":(1,K),"c":(2,K),"d":(3,K)},T)),{"a","c"})
    def test_old_change_not_proof(self):
        r=freshness(payload(None),{KEY:(2,T-timedelta(hours=1))},T)
        self.assertEqual(r["medianSecondsSinceRecordedChange"],3600)
        self.assertFalse(r["ageAloneProvesStaleness"])
        self.assertIsNone(r["medianReportedChangeToRecordedChangeSeconds"])
    def test_valid_delay(self):
        r=freshness(payload((T-timedelta(seconds=3)).isoformat()),{KEY:(2,T)},T)
        self.assertEqual(r["medianReportedChangeToRecordedChangeSeconds"],3)
    def test_future_source(self):
        r=freshness(payload(K.isoformat()),{KEY:(2,T)},T)
        self.assertEqual(r["bookmakerTimestampInvalid"],1)
    def test_timestamp_quality_partition(self):
        for raw, missing, invalid, valid in (
            (None, 1, 0, 0),
            ("not-a-date", 0, 1, 0),
            (K.isoformat(), 0, 1, 0),
            (T.isoformat(), 0, 0, 1),
        ):
            with self.subTest(raw=raw):
                r=freshness(payload(raw),{KEY:(2,T)},T)
                self.assertEqual(r["bookmakerTimestampMissing"],missing)
                self.assertEqual(r["bookmakerTimestampInvalid"],invalid)
                self.assertEqual(r["validBookmakerTimestamps"],valid)
                self.assertEqual(missing+invalid+valid,r["observations"])
    def test_disabled(self):
        self.assertEqual(run("key",False,lambda req:self.fail("network"))["status"],"disabled")
    def test_no_key(self):
        self.assertEqual(run("",True,lambda req:self.fail("network"))["status"],"account_guard_blocked")
    def test_two_fixture_budget(self):
        from urllib.parse import parse_qs,urlsplit
        now=[T]
        rows=[{"fixtureId":f,"sportId":10,"statusId":0,"hasOdds":True,"tournamentId":i,"startTime":K.isoformat()} for i,f in enumerate(("a","b"),1)]
        def read(req):
            if "/account?" in req.full_url:
                return {"current_subscription_id":"a","subscriptions":[{"subscription_id":"a","is_active":True,"price":0,"request_limit":250,"request_count":0}]}
            return rows
        def board(req):
            fid=parse_qs(urlsplit(req.full_url).query)["fixtureId"][0]
            p={"price":2,"active":True,"changedAt":T.isoformat(),"bookmakerChangedAt":None}
            return dict(next(x for x in rows if x["fixtureId"]==fid),bookmakerOdds={"a":{"bookmakerIsActive":True,"suspended":False,"markets":{"m":{"marketActive":True,"outcomes":{"o":{"players":{"0":p}}}}}}})
        def sleep(s): now[0]+=timedelta(seconds=s)
        r=run("key",True,read,board,lambda:now[0],sleep)
        self.assertEqual(r["quotaCallsAttempted"],5)
        self.assertEqual(r["completedPairs"],2)
        self.assertEqual(r["status"],"complete")
        self.assertEqual(reconcile(r)["validPairs"],2)
        self.assertEqual(reconcile(r)["sourceTimestampMissingPct"],100)
        for key in ("validPairs","paired","changedSharePct","refreshedSamePrice"):
            broken=deepcopy(r)
            broken["samples"][0]["comparison"][key]=999
            with self.subTest(key=key), self.assertRaises(ValueError):
                reconcile(broken)
        broken=deepcopy(r)
        broken["samples"][0]["firstQuality"]["bookmakerTimestampMissing"]=0
        with self.assertRaises(ValueError):
            reconcile(broken)
        broken=deepcopy(r)
        broken["quotaCallsAttempted"]=6
        with self.assertRaises(ValueError):
            reconcile(broken)
    def test_incomplete_report_not_verified(self):
        self.assertEqual(reconcile(run("",False)),{"status":"not_complete"})

if __name__=="__main__":
    unittest.main()

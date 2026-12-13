import unittest
import io
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from datetime import datetime, timezone, timedelta
from oddspapi_settled_coverage import fixture_inventory, history_coverage, run, validation_reason, provider_error_code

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
    def test_missing_odds_flag_rejected(self):
        with self.assertRaises(ValueError):
            fixture_inventory([dict(ROW,hasOdds=None)],START,NOW)
    def test_inventory_without_odds_is_distinct(self):
        def reader(req):
            if "/account?" in req.full_url:
                return {"current_subscription_id":"a","subscriptions":[{"subscription_id":"a","is_active":True,"price":0,"request_limit":250,"request_count":0}]}
            params=parse_qs(urlsplit(req.full_url).query)
            if "/historical-odds?" in req.full_url:
                self.assertEqual(params["fixtureId"],["sample"])
                return {"fixtureId":"sample","bookmakers":{"pinnacle":{"markets":{"101":{"outcomes":{"101":{"players":{"0":[{"createdAt":(START-timedelta(minutes=5)).isoformat(),"price":2.0,"active":True}]}}}}}}}}
            self.assertNotIn("hasOdds",params)
            return [dict(ROW,hasOdds=False)]
        report=run("key",True,reader,NOW)
        self.assertEqual(report["settledFixtureCount"],1)
        self.assertEqual(report["fixtureCount"],0)
        self.assertEqual(report["requestsAttempted"],2)
        self.assertTrue(report["historicalSampleAttempted"])
        self.assertFalse(report["sampleCurrentOddsFlag"])
        self.assertEqual(report["status"],"sample_received")
        self.assertEqual(report["sample"]["prematchActiveTimestamps"],1)
    def test_empty_history_not_counted_as_success(self):
        def reader(req):
            if "/account?" in req.full_url:
                return {"current_subscription_id":"a","subscriptions":[{"subscription_id":"a","is_active":True,"price":0,"request_limit":250,"request_count":0}]}
            if "/historical-odds?" in req.full_url:
                return {"fixtureId":"sample","bookmakers":{}}
            return [dict(ROW,hasOdds=False)]
        report=run("key",True,reader,NOW)
        self.assertEqual(report["status"],"sample_without_active_prematch_timestamps")
        self.assertTrue(report["historicalSampleAttempted"])
    def test_sanitized_fixture_error(self):
        def reader(req):
            if "/account?" in req.full_url:
                return {"current_subscription_id":"a","subscriptions":[{"subscription_id":"a","is_active":True,"price":0,"request_limit":250,"request_count":0}]}
            raise HTTPError(req.full_url,404,"not found",{},io.BytesIO(b'{"error":{"code":"FIXTURE_NOT_FOUND","message":"secret"}}'))
        report=run("key",True,reader,NOW)
        self.assertEqual(report["stage"],"fixtures")
        self.assertEqual(report["providerErrorCode"],"FIXTURE_NOT_FOUND")
        self.assertIsNone(report["fixtureCount"])
        self.assertNotIn("secret",str(report))
    def test_validation_reason_sanitized(self):
        self.assertEqual(validation_reason(ValueError("inventory_size_limit")),"inventory_size_limit")
        self.assertEqual(validation_reason(ValueError("private payload secret")),"missing_or_invalid_field")
        self.assertEqual(validation_reason(KeyError("private field")),"missing_or_invalid_field")
    def test_invalid_inventory_reason(self):
        def reader(req):
            if "/account?" in req.full_url:
                return {"current_subscription_id":"a","subscriptions":[{"subscription_id":"a","is_active":True,"price":0,"request_limit":250,"request_count":0}]}
            return [dict(ROW,categorySlug=None)]
        report=run("key",True,reader,NOW)
        self.assertEqual(report["status"],"invalid_response")
        self.assertEqual(report["validationReason"],"missing_category")
        self.assertEqual(report["inventoryRowsReceived"],1)
        self.assertIsNone(report["fixtureCount"])
    def test_half_open_window_isolation(self):
        before=dict(ROW,fixtureId="before",startTime=(START-timedelta(seconds=1)).isoformat())
        boundary=dict(ROW,fixtureId="boundary",startTime=NOW.isoformat())
        within=dict(ROW,fixtureId="within",startTime=(NOW-timedelta(seconds=1)).isoformat())
        counts={"beforeWindow":0,"atOrAfterWindow":0}
        result=fixture_inventory([before,ROW,boundary,within],START,NOW,counts)
        self.assertEqual(set(result),{"sample","within"})
        self.assertEqual(counts,{"beforeWindow":1,"atOrAfterWindow":1})
    def test_duplicate_outside_window_rejected(self):
        row=dict(ROW,startTime=NOW.isoformat())
        with self.assertRaises(ValueError):
            fixture_inventory([row,row],START,NOW)
    def test_outside_window_only_no_history_request(self):
        def reader(req):
            if "/account?" in req.full_url:
                return {"current_subscription_id":"a","subscriptions":[{"subscription_id":"a","is_active":True,"price":0,"request_limit":250,"request_count":0}]}
            self.assertIn("/fixtures?",req.full_url)
            return [dict(ROW,startTime=NOW.isoformat())]
        report=run("key",True,reader,NOW)
        self.assertEqual(report["status"],"no_in_window_fixtures")
        self.assertEqual(report["inventoryRowsReceived"],1)
        self.assertEqual(report["excludedOutsideWindow"],{"beforeWindow":0,"atOrAfterWindow":1})
        self.assertEqual(report["fixtureCount"],0)
        self.assertEqual(report["requestsAttempted"],1)
        self.assertIsNone(report["sample"])
    def test_bounded_multi_fixture_coverage(self):
        rows=[dict(ROW,fixtureId=str(i),categorySlug=str(i%3),hasOdds=False) for i in range(6)]
        calls=[]
        waits=[]
        def reader(req):
            if "/account?" in req.full_url:
                return {"current_subscription_id":"a","subscriptions":[{"subscription_id":"a","is_active":True,"price":0,"request_limit":250,"request_count":0}]}
            if "/fixtures?" in req.full_url:
                return rows
            fid=parse_qs(urlsplit(req.full_url).query)["fixtureId"][0]
            calls.append(fid)
            if fid=="1":
                raise HTTPError(req.full_url,404,"missing",{},io.BytesIO(b'{}'))
            return {"fixtureId":fid,"bookmakers":{}}
        report=run("key",True,reader,NOW,sample_count=3,sleeper=waits.append)
        self.assertEqual(calls,["0","1","2"])
        self.assertEqual(waits,[6,6])
        self.assertEqual(report["spacingWaits"],2)
        q=report["historicalCoverage"]
        self.assertEqual(q["selectedCategories"],3)
        self.assertEqual(q["attemptedFixtures"],3)
        self.assertEqual(q["emptyFixtures"],2)
        self.assertEqual(q["failedFixtures"],1)
        self.assertEqual(q["providerErrorCounts"],{"unknown":1})
        self.assertEqual(q["unattemptedFixtures"],0)
        self.assertEqual(report["requestsAttempted"],4)
        self.assertEqual(report["status"],"partial_history_coverage")
    def test_error_code_shapes_and_redaction(self):
        for payload,expected in [(b'{"code":"FIXTURE_NOT_FOUND","message":"private"}',"FIXTURE_NOT_FOUND"),(b'{"error":{"code":"RESTRICTED_ACCESS"}}',"RESTRICTED_ACCESS"),(b'{"code":"private"}',None),(b'[]',None),(b'invalid',None)]:
            exc=HTTPError("https://example.invalid",404,"not found",{},io.BytesIO(payload))
            self.assertEqual(provider_error_code(exc),expected)
    def test_restricted_404_stops_sampling(self):
        rows=[dict(ROW,fixtureId=str(i),categorySlug=str(i)) for i in range(3)]
        def reader(req):
            if "/account?" in req.full_url:
                return {"current_subscription_id":"a","subscriptions":[{"subscription_id":"a","is_active":True,"price":0,"request_limit":250,"request_count":0}]}
            if "/fixtures?" in req.full_url:
                return rows
            raise HTTPError(req.full_url,404,"restricted",{},io.BytesIO(b'{"code":"RESTRICTED_ACCESS","message":"private"}'))
        report=run("key",True,reader,NOW,sample_count=3,sleeper=lambda s:self.fail("unexpected continuation"))
        self.assertEqual(report["providerErrorCode"],"RESTRICTED_ACCESS")
        self.assertEqual(report["historicalCoverage"]["providerErrorCounts"],{"RESTRICTED_ACCESS":1})
        self.assertEqual(report["historicalCoverage"]["unattemptedFixtures"],2)
        self.assertEqual(report["requestsAttempted"],2)
        self.assertNotIn("private",str(report))
    def test_rate_limit_stops_sampling(self):
        rows=[dict(ROW,fixtureId=str(i),categorySlug=str(i)) for i in range(3)]
        def reader(req):
            if "/account?" in req.full_url:
                return {"current_subscription_id":"a","subscriptions":[{"subscription_id":"a","is_active":True,"price":0,"request_limit":250,"request_count":0}]}
            if "/fixtures?" in req.full_url:
                return rows
            raise HTTPError(req.full_url,429,"limit",{},io.BytesIO(b'{}'))
        report=run("key",True,reader,NOW,sample_count=3)
        self.assertEqual(report["status"],"http_429")
        self.assertEqual(report["historicalCoverage"]["unattemptedFixtures"],2)
        self.assertEqual(report["requestsAttempted"],2)
    def test_sample_count_bound(self):
        with self.assertRaises(ValueError):
            run("key",False,sample_count=6)
    def test_older_date_window_and_category_count(self):
        for age in (7,30,90):
            start=NOW-timedelta(days=age)
            end=start+timedelta(days=1)
            rows=[dict(ROW,fixtureId=str(i),categorySlug=str(i),startTime=start.isoformat(),hasOdds=False) for i in range(3)]
            def reader(req):
                if "/account?" in req.full_url:
                    return {"current_subscription_id":"a","subscriptions":[{"subscription_id":"a","is_active":True,"price":0,"request_limit":250,"request_count":0}]}
                params=parse_qs(urlsplit(req.full_url).query)
                if "/fixtures?" in req.full_url:
                    self.assertEqual(params["from"],[start.strftime("%Y-%m-%dT%H:%M:%SZ")])
                    self.assertEqual(params["to"],[end.strftime("%Y-%m-%dT%H:%M:%SZ")])
                    return rows
                return {"fixtureId":params["fixtureId"][0],"bookmakers":{}}
            report=run("key",True,reader,NOW,days_ago=age)
            self.assertEqual(report["requestedWindowUTC"],{"start":start.isoformat(),"endExclusive":end.isoformat()})
            self.assertEqual(report["requestedDaysAgo"],age)
            self.assertEqual(report["settledCategoryCount"],3)
            self.assertEqual(report["settledFixtureCount"],3)
            self.assertEqual(report["requestsAttempted"],2)
    def test_unsupported_date_rejected_before_network(self):
        for age in (0,-1,2,91,True):
            with self.assertRaises(ValueError):
                run("key",True,lambda req:self.fail("network"),days_ago=age)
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

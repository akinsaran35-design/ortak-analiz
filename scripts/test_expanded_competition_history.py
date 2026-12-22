import unittest
import json
from urllib.error import HTTPError
from datetime import date,datetime
from expanded_competition_history import parse, deduplicate, season_windows, replay, load_season
from results_source_pilot import TR

class HistoryTests(unittest.TestCase):
    def test_window(self):
        w=list(season_windows(2024))
        self.assertEqual(len(w),12)
        self.assertEqual(w[0][0],date(2024,7,1))
        self.assertEqual(w[-1][1],date(2025,7,1))
        self.assertTrue(all(a[1]==b[0] for a,b in zip(w,w[1:])))
    def event(self,kind="STATUS_FULL_TIME",stamp="2024-08-01T19:00:00+03:00"):
        return dict(id="1",date=stamp,competitions=[dict(date=stamp,status={"type":{"completed":True,"name":kind}},competitors=[dict(homeAway="home",team={"id":"10"},score="2"),dict(homeAway="away",team={"id":"20"},score="1")])])
    def test_only_regulation_and_window(self):
        now=datetime(2026,12,15,tzinfo=TR)
        rows,ex=parse({"events":[self.event(),self.event("STATUS_FINAL_PEN"),self.event(stamp="2024-09-01T19:00:00+03:00")]},date(2024,7,1),date(2024,9,1),now)
        self.assertEqual(rows,[("1","2024-08-01","10","20",2,1)])
        self.assertEqual(ex["not_regulation_final"],1)
        self.assertEqual(ex["outside_window"],1)
        with self.assertRaises(ValueError):parse({"events":[{}]*1000},date(2024,7,1),date(2024,9,1),now)
    def test_conflicts(self):
        a=("1","2024-08-01","10","20",2,1)
        b=(*a[:4],0,0)
        self.assertEqual(deduplicate([a,a]),([a],0))
        self.assertEqual(deduplicate([a,b]),([],1))
    def test_no_same_day_leakage(self):
        train=[(str(i),"2024-08-01","10","20",2,1) for i in range(30)]
        # A new team must not become eligible from earlier rows on the same day.
        test=[(str(i+100),"2025-08-01","30","20",1,1) for i in range(8)]
        self.assertEqual(replay(train,test)["tested"],0)
        test.append(("999","2025-08-02","30","20",1,1))
        self.assertEqual(replay(train,test)["tested"],1)
        self.assertFalse(replay(train,test)["productionEnabled"])
        with self.assertRaises(ValueError):replay(train,train)
    def test_current_season_does_not_request_future_months(self):
        calls=[]
        def reader(url):
            calls.append(url)
            if "dates=202701" in url:
                raise OSError("future month unavailable")
            return json.dumps({"events":[]}).encode()
        rows,report=load_season("aus.1",2026,datetime(2026,12,22,tzinfo=TR),reader)
        self.assertEqual(len(calls),6)
        self.assertEqual(report["errors"],[])
        self.assertEqual(rows,[])
    def test_network_failure_not_complete(self):
        def fail(url):raise OSError("offline")
        rows,report=load_season("eng.fa",2024,datetime(2026,12,15,tzinfo=TR),fail)
        self.assertEqual(rows,[])
        self.assertEqual(len(report["errors"]),12)
        self.assertEqual(sum(x["error"]=="not_attempted_after_consecutive_failures" for x in report["errors"]),9)
        self.assertFalse(report["coverageVerified"])
    def test_month_query_fallback_and_status(self):
        calls=[]
        def reader(url):
            calls.append(url)
            if "&limit=" in url:raise HTTPError(url,400,"unsupported",None,None)
            events=[self.event(stamp="2024-08-01T19:00:00+03:00")] if "dates=202408" in url else []
            return json.dumps({"events":events}).encode()
        rows,report=load_season("eng.fa",2024,datetime(2026,12,15,tzinfo=TR),reader)
        self.assertEqual(len(rows),1)
        self.assertEqual(len(calls),24)
        self.assertEqual(report["errors"],[])
        self.assertEqual(report["windows"][0]["attempts"][0]["httpStatus"],400)
        self.assertFalse(report["coverageVerified"])
    def test_truncation_is_not_a_success(self):
        def reader(url):
            if "&limit=" in url:raise HTTPError(url,404,"unsupported",None,None)
            return json.dumps({"events":[self.event()]*25}).encode()
        rows,report=load_season("eng.fa",2024,datetime(2026,12,15,tzinfo=TR),reader)
        self.assertEqual(rows,[])
        self.assertEqual(len(report["errors"]),12)
        self.assertFalse(report["coverageVerified"])
    def test_month_boundary_is_accepted_only_inside_season(self):
        now=datetime(2026,12,15,tzinfo=TR)
        rows,ex=parse({"events":[self.event(stamp="2024-07-31T23:30:00+03:00")]},date(2024,8,1),date(2024,9,1),now,season_bounds=(date(2024,7,1),date(2025,7,1)))
        self.assertEqual(rows,[("1","2024-07-31","10","20",2,1)])
        self.assertEqual(ex["accepted_month_boundary"],1)
        rows,ex=parse({"events":[self.event(stamp="2024-06-30T23:30:00+03:00")]},date(2024,7,1),date(2024,8,1),now,season_bounds=(date(2024,7,1),date(2025,7,1)))
        self.assertEqual(rows,[])
        self.assertEqual(ex["outside_season_boundary"],1)
        rows,ex=parse({"events":[self.event(stamp="2024-07-29T23:30:00+03:00")]},date(2024,8,1),date(2024,9,1),now,season_bounds=(date(2024,7,1),date(2025,7,1)))
        self.assertEqual(rows,[])
        self.assertEqual(ex["outside_window"],1)
if __name__=="__main__":unittest.main()

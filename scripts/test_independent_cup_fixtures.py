"""Regression tests for isolated fixture expansion; no external calls."""
import unittest
from datetime import datetime, timedelta
from independent_fixtures import build_report, expanded_boards, EXTRA_COMPETITIONS
from scoreboard_snapshot import TR
from league_config import LEAGUES

class ExpandedFixturesTest(unittest.TestCase):
    def test_seven_days_and_extra_codes(self):
        now=datetime.fromisoformat("2026-12-14T22:30:00+00:00")
        calls=[]
        def reader(now,query_date,extra_codes):
            calls.append((query_date,extra_codes))
            return {"date":query_date,"groups":[]}
        expanded_boards(now,reader)
        self.assertEqual(sorted(d for d,_ in calls),["2026-12-"+str(i) for i in range(15,22)])
        self.assertTrue(all(c==tuple(EXTRA_COMPETITIONS) for _,c in calls))
        self.assertFalse(set(EXTRA_COMPETITIONS)&{code for _,code,_ in LEAGUES})
        self.assertEqual(len(LEAGUES),9)

    def test_cups_only_observed_future_and_no_predictions(self):
        now=datetime(2026,12,15,12,tzinfo=TR)
        def event(id,offset=1,status="STATUS_SCHEDULED"):
            return dict(eventId=str(id),home="A",away="B",kickoff=(now+timedelta(hours=offset)).isoformat(),state="pre",status=status)
        def group(code,rows,error=None,invalid=0):
            return dict(league=code,leagueName=code,rows=rows,error=error,invalid=invalid)
        report=build_report(now,[dict(date="2026-12-15",groups=[
            group("eng.league_cup",[event(1),event(2,-1),event(3,status="STATUS_POSTPONED")]),
            group("uefa.europa.conf",[event(4)],error="HTTPError"),
            group("ind.1",[event(5)],invalid=1),
            group("ksa.1",[event(6),event(6)]),
        ])])
        self.assertEqual([r["eventId"] for r in report["rows"]],["1"])
        self.assertEqual(report["rows"][0]["league"],"İngiltere Lig Kupası")
        self.assertFalse(report["predictionsEnabled"])
        self.assertFalse(report["usedForSettlement"])
        self.assertEqual([g["healthy"] for g in report["coverage"]],[True,False,False,True])

if __name__=="__main__": unittest.main()

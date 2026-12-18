"""Regression tests for isolated fixture expansion; no external calls."""
import unittest
from datetime import datetime, timedelta
from independent_fixtures import build_report, expanded_boards, EXTRA_COMPETITIONS, EXPANDED_FORECAST_LEAGUES
from scoreboard_snapshot import TR
from league_config import LEAGUES

class ExpandedFixturesTest(unittest.TestCase):
    def test_requested_leagues_are_fixture_and_history_eligible(self):
        requested = {"jpn.1", "ksa.1", "bel.1", "sco.1", "aus.1", "ger.2", "esp.2", "ita.2"}
        league_names={**EXTRA_COMPETITIONS,**EXPANDED_FORECAST_LEAGUES}
        self.assertTrue(requested.issubset(league_names))

        now=datetime(2026,12,15,12,tzinfo=TR)
        snapshots=[dict(date="2026-12-16",groups=[
            dict(league=code,leagueName=league_names[code],error=None,invalid=0,
                 rows=[dict(eventId=str(i),home=f"Club {i}",away=f"Club {i+1}",
                            homeId=str(i+100),awayId=str(i+200),
                            kickoff="2026-12-16T18:00:00+03:00",state="pre",
                            status="STATUS_SCHEDULED")])
            for i,code in enumerate(sorted(requested),1)
        ])]
        report=build_report(now,snapshots)
        by_code={row["code"]:row for row in report["rows"]}
        self.assertEqual(set(by_code),requested)
        for code,row in by_code.items():
            self.assertTrue(row["homeId"].isdigit() and row["awayId"].isdigit(),code)
            self.assertNotEqual(row["homeId"],row["awayId"],code)
        self.assertEqual({r["code"] for r in report["expandedForecastCoverage"]},EXPANDED_FORECAST_LEAGUES.keys())

    def test_seven_days_and_extra_codes(self):
        now=datetime.fromisoformat("2026-12-14T22:30:00+00:00")
        calls=[]
        def reader(now,query_date,extra_codes):
            calls.append((query_date,extra_codes))
            return {"date":query_date,"groups":[]}
        expanded_boards(now,reader)
        self.assertEqual(sorted(d for d,_ in calls),["2026-12-"+str(i) for i in range(15,22)])
        self.assertTrue(all(c==tuple((*EXTRA_COMPETITIONS,*EXPANDED_FORECAST_LEAGUES)) for _,c in calls))
        self.assertFalse(set(EXTRA_COMPETITIONS)&{code for _,code,_ in LEAGUES})
        self.assertEqual(len(LEAGUES),9)

    def test_cups_only_observed_future_and_no_predictions(self):
        now=datetime(2026,12,15,12,tzinfo=TR)
        def event(id,offset=1,status="STATUS_SCHEDULED"):
            return dict(eventId=str(id),home="A",away="B",homeId="101",awayId="202",kickoff=(now+timedelta(hours=offset)).isoformat(),state="pre",status=status)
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
        self.assertEqual((report["rows"][0]["homeId"], report["rows"][0]["awayId"]), ("101", "202"))
        self.assertFalse(report["predictionsEnabled"])
        self.assertFalse(report["usedForSettlement"])
        self.assertEqual([g["healthy"] for g in report["coverage"]],[True,False,False,True])

if __name__=="__main__": unittest.main()

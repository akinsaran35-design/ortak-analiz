import unittest
from datetime import date,datetime,timedelta
from unittest.mock import patch
from current_season_xg_preflight import audit,build,TR

class PreflightTests(unittest.TestCase):
    def test_history_cutoff_and_schedule(self):
        now=datetime(2026,12,1,12,tzinfo=TR)
        rows={(date(2026,11,10)+timedelta(days=i*3),"arsenal","chelsea"):(i+1,1,0,(1.,.5)) for i in range(5)}
        rows[(now.date(),"arsenal","chelsea")]=(100,9,9,(9.,9.))
        reference=[dict(date=k[0].isoformat(),home=k[1],away=k[2],score=[1,0]) for k in rows if k[0]<now.date()]
        fixture=dict(eventId="10",date="2026-12-02",home="arsenal",away="chelsea")
        def batches(code,day,now,reader):
            return ([fixture] if day==date(2026,12,2) else []),None
        with patch("current_season_xg_preflight.parse",return_value=(rows,{})),patch("current_season_xg_preflight.fetch_season",return_value=(reference,{"error":None})),patch("current_season_xg_preflight.fixture_batch",side_effect=batches):
            report=audit("en.1",2026,now,lambda _:b"x")
            self.assertEqual(report["status"],"coverage_passed")
            self.assertEqual(report["priorXgSourceRows"],5)
            self.assertEqual(report["eligibleFixtures"],1)
        with patch("current_season_xg_preflight.parse",return_value=(rows,{})),patch("current_season_xg_preflight.fetch_season",return_value=(reference+[dict(date="2026-11-30",home="everton",away="fulham",score=[1,0])],{"error":None})),patch("current_season_xg_preflight.fixture_batch") as batch:
            self.assertEqual(audit("en.1",2026,now,lambda _:b"x")["status"],"coverage_gate_failed")
            batch.assert_not_called()
    def test_failure_no_forecasts(self):
        def fail(_):raise OSError("unavailable")
        report=build(datetime(2026,12,1,12,tzinfo=TR),fail)
        self.assertEqual(report["coveragePassed"],0)
        self.assertEqual(report["forecastsRecorded"],0)
        self.assertFalse(report["productionModelValidated"])
if __name__=="__main__":unittest.main()

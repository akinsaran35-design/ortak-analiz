import unittest
from datetime import date,datetime,timedelta,timezone
from team_strength_research import replay
from warehouse_shadow_forecasts import fixture_rates,canonical,fresh_history_stamp,validate_model_dates,validate_current_identities,history_coverage
class ShadowTests(unittest.TestCase):
    def test_targets_never_update_history(self):
        today=date(2026,11,29)
        rows={(today-timedelta(days=60-i),"a","b"):(i%3,1) for i in range(60)}
        d=today+timedelta(days=1)
        a=replay(rows,d,include_identity=True,targets=[(d,"a","b"),(d+timedelta(days=1),"a","b")])
        b=replay(rows,d,include_identity=True,targets=[(d+timedelta(days=1),"a","b")])
        self.assertEqual(len(a),2)
        self.assertEqual(a[1],b[0])
        self.assertEqual(a[0][2:4],(None,None))
        self.assertEqual(fixture_rates(rows,d,"a","b",today,5),a[0][1])
        with self.assertRaises(ValueError):fixture_rates(rows,d,"a","b",today+timedelta(days=30),5)
    def test_current_history_freshness(self):
        now=datetime(2026,11,30,18,tzinfo=timezone(timedelta(hours=3)))
        daily=now-timedelta(minutes=10)
        self.assertEqual(fresh_history_stamp(now.isoformat(),daily.isoformat(),now),now)
        for bad in (daily-timedelta(seconds=1),now+timedelta(seconds=1),now-timedelta(days=1)):
            with self.assertRaises(ValueError):
                fresh_history_stamp(bad.isoformat(),daily.isoformat(),now)
        with self.assertRaises(ValueError):
            fresh_history_stamp(now.replace(tzinfo=None).isoformat(),daily.isoformat(),now)
    def test_history_coverage_uses_score_date_not_capture(self):
        today=date(2026,11,30)
        stamp="2026-11-30T18:49:52+03:00"
        stale=history_coverage([{"date":"2026-09-20"}],stamp,today)
        self.assertEqual(stale["latestCompletedDate"],"2026-09-20")
        self.assertEqual(stale["daysSinceLatestCompleted"],71)
        self.assertEqual(stale["coverageStatus"],"stale")
        self.assertEqual(stale["capturedAt"],stamp)
        self.assertEqual(history_coverage([{"date":"2026-11-09"}],stamp,today)["coverageStatus"],"recent")
        self.assertEqual(history_coverage([],None,today)["coverageStatus"],"unavailable")
    def test_model_chronology(self):
        today=date(2026,11,30)
        package=dict(version=1,trainingCutoffExclusive="2024-07-01",selectionCutoffExclusive="2025-07-01")
        validate_model_dates(package,today)
        for changes in (dict(version=2),dict(selectionCutoffExclusive=today.isoformat()),dict(trainingCutoffExclusive="2026-07-01")):
            with self.assertRaises(ValueError):
                validate_model_dates(dict(package,**changes),today)
    def test_duplicate_current_identity(self):
        d=date(2026,11,20)
        rows=[((d,"Man City","Arsenal"),(2,1)),((d,"Manchester City FC","Arsenal FC"),(2,1))]
        validate_current_identities("en.1",rows[:1],d+timedelta(days=1))
        with self.assertRaises(ValueError):
            validate_current_identities("en.1",rows,d+timedelta(days=1))
    def test_canonical_conflict(self):
        d=date(2026,11,20)
        with self.assertRaises(ValueError):
            canonical("en.1",[((d,"Man City","Arsenal"),(2,1)),((d,"Manchester City FC","Arsenal FC"),(0,0))],d+timedelta(days=1))
if __name__=="__main__":unittest.main()

import unittest,json
from datetime import datetime,timedelta
from live_result_coverage_audit import build,inspect
from results_source_pilot import TR

NOW=datetime(2026,12,1,18,30,tzinfo=TR)
def record(league="afc.champions"):
    return dict(league=league,eventId="123",kickoff=(NOW-timedelta(hours=3)).isoformat(),home="A",away="B",score=[1,0])
def payload(r,status="STATUS_FULL_TIME",completed=True,score=(2,1)):
    return {"header":{"competitions":[{"id":r["eventId"],"date":r["kickoff"],"status":{"type":{"name":status,"state":"post","completed":completed}},"competitors":[{"homeAway":s,"team":{"displayName":r[s]},"score":str(v)} for s,v in zip(("home","away"),score)]}]}}
class Tests(unittest.TestCase):
    def test_observation_only(self):
        r=record();report=build({"x":r},{},NOW,lambda _:json.dumps(payload(r)).encode())
        self.assertEqual(report["counts"],{"single_source_final":1})
        self.assertEqual(report["observations"]["x"]["observedScore"],[2,1])
        self.assertFalse(report["usedForSettlement"])
        self.assertFalse(report["observations"]["x"]["independentlyVerified"])
        self.assertEqual(build({"x":r},report,NOW+timedelta(hours=1),lambda _:self.fail("unexpected repeat"))["probes"],0)
    def test_reject_identity(self):
        r=record();p=payload(r);p["header"]["competitions"][0]["id"]="999"
        with self.assertRaises(ValueError):inspect(p,r)
    def test_reject_non_regulation_or_conflict(self):
        r=record()
        self.assertEqual(inspect(payload(r,"STATUS_FINAL_PEN"),r)["status"],"not_confirmed_full_time")
        self.assertEqual(inspect(payload(r,completed=False),r)["status"],"not_confirmed_full_time")
        self.assertEqual(inspect(payload(r,score=(0,1)),r)["status"],"score_conflict")
    def test_existing_route_and_early(self):
        r=record();r["kickoff"]=(NOW-timedelta(minutes=60)).isoformat()
        report=build({"x":r,"y":record("en.1")},{},NOW,lambda _:self.fail("unexpected request"))
        self.assertEqual(report["counts"],{"awaiting_first_probe":1,"dual_source_route_available":1})
        self.assertEqual(report["probes"],0)
if __name__=="__main__":unittest.main()

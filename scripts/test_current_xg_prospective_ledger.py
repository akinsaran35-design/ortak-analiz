import unittest
from datetime import datetime,timedelta
from current_xg_prospective_ledger import capture,settle,empty,summary,MODELS,MARKETS,match_key
from results_source_pilot import TR
class LedgerTest(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,1,1,12,tzinfo=TR)
        self.p=dict(league="en.1",date="2026-01-02",home="Arsenal",away="Chelsea",kickoff="2026-01-02T20:00:00+03:00",capturedAt=self.now.isoformat(),models={m:{"probabilities":dict.fromkeys(MARKETS,.75)} for m in MODELS})
        self.report=dict(mode="isolated_shadow_preview",productionEnabled=False,productionModelValidated=False,updatedAt=self.now.isoformat(),completedAt=self.now.isoformat(),previews=[self.p])
        self.row=dict(league="en.1",date=self.p["date"],home="Arsenal",away="Chelsea",result=[1,1],sources=["https://one.example/a","https://two.example/b"])
    def test_capture_and_settle(self):
        l=empty()
        self.assertEqual(capture(l,self.report,self.now),1)
        self.assertEqual(capture(l,self.report,self.now),0)
        self.p["models"]["fixed_blend"]["probabilities"]["over15"]=.99
        self.assertEqual(capture(l,self.report,self.now),0)
        self.assertEqual(settle(l,[self.row],self.now+timedelta(days=1)),0)
        self.assertEqual(settle(l,[self.row],self.now+timedelta(days=2)),1)
        self.assertEqual(settle(l,[dict(self.row,result=[0,0])],self.now+timedelta(days=3)),0)
        self.assertEqual(summary(l)["models"]["fixed_blend"]["over15"],.0625)
        self.assertEqual(summary(l)["settled"],1)
    def test_conflict_and_duplicates(self):
        l=empty()
        self.report["previews"]=[self.p,self.p]
        self.assertEqual(capture(l,self.report,self.now),0)
        self.report["previews"]=[self.p]
        capture(l,self.report,self.now)
        later=self.now+timedelta(days=2)
        self.assertEqual(settle(l,[dict(self.row,sources=["https://one.example/a","https://one.example/b"])],later),0)
        self.assertEqual(settle(l,[self.row,dict(self.row,result=[0,0])],later),0)
        self.assertIsNone(summary(l)["models"]["goals_only"]["over15"])
    def test_stale_and_same_day(self):
        l=empty()
        with self.assertRaises(ValueError):capture(l,self.report,self.now+timedelta(minutes=31))
        self.p["date"]="2026-01-01"
        self.p["kickoff"]="2026-01-01T20:00:00+03:00"
        self.assertEqual(capture(l,self.report,self.now),0)
if __name__=="__main__":unittest.main()

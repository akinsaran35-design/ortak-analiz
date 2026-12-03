import unittest
from datetime import datetime,timedelta
from current_xg_prospective_ledger import capture,settle,empty,summary,MODELS,MARKETS,match_key
from results_source_pilot import TR
from current_xg_prospective_ledger import capture_pairs,paired_view,PAIRED_MODELS
from current_xg_prospective_ledger import paired_evidence
class LedgerTest(unittest.TestCase):
    def test_paired_evidence_requires_sample_and_keeps_empty_metrics_null(self):
        l=empty()
        d=paired_evidence(l)
        self.assertIsNone(d["markets"]["over15"]["models"]["archived_daily"]["classificationAccuracy"])
        self.assertIsNone(d["markets"]["over15"]["comparisons"]["fixed_blend"]["meanBrierImprovement"])
        for i in range(100):
            l["records"][str(i)]=dict(date=(self.now+timedelta(days=i//5)).date().isoformat(),result=[1,1],probabilities={m:dict.fromkeys(MARKETS,.75 if m!="archived_daily" else .5) for m in PAIRED_MODELS})
        d=paired_evidence(l)
        o=d["markets"]["over15"]
        self.assertTrue(o["reviewSampleSufficient"])
        self.assertEqual(o["dateBlocks"],20)
        self.assertEqual(o["comparisons"]["fixed_blend"]["meanBrierImprovement"],.1875)
        self.assertEqual(o["comparisons"]["fixed_blend"]["interval95"],[.1875,.1875])
        self.assertEqual(o["comparisons"]["fixed_blend"]["status"],"positive_interval_research")
        self.assertFalse(d["automaticApproval"])
        self.assertEqual(d["markets"]["over25"]["comparisons"]["fixed_blend"]["status"],"negative_interval_research")
        del l["records"]["99"]
        self.assertIsNone(paired_evidence(l)["markets"]["over15"]["comparisons"]["fixed_blend"]["interval95"])

    def setUp(self):
        self.now=datetime(2026,1,1,12,tzinfo=TR)
        self.p=dict(league="en.1",date="2026-01-02",home="Arsenal",away="Chelsea",kickoff="2026-01-02T20:00:00+03:00",capturedAt=self.now.isoformat(),models={m:{"probabilities":dict.fromkeys(MARKETS,.75)} for m in MODELS})
        self.report=dict(mode="isolated_shadow_preview",productionEnabled=False,productionModelValidated=False,updatedAt=self.now.isoformat(),completedAt=self.now.isoformat(),previews=[self.p])
        self.row=dict(league="en.1",date=self.p["date"],home="Arsenal",away="Chelsea",result=[1,1],sources=["https://one.example/a","https://two.example/b"])
    def test_paired_capture_and_settlement(self):
        self.p["eventId"]="123"
        pair=dict(league=self.p["league"],date=self.p["date"],home=self.p["home"],away=self.p["away"],eventId="123",kickoff=self.p["kickoff"],recordedAt=self.now.isoformat(),baselineRecordedAt=self.now.isoformat(),shadowCapturedAt=self.now.isoformat(),result=None,models={m:dict.fromkeys(MARKETS,.75 if m!="archived_daily" else .5) for m in PAIRED_MODELS})
        self.report["archivedBaselineComparison"]=dict(mode="read_only_same_fixture_candidates",productionEnabled=False,sameCaptureDayRequired=True,pairs=[pair])
        l=empty()
        self.assertEqual(capture_pairs(l,self.report,self.now),1)
        self.assertEqual(capture_pairs(l,self.report,self.now),0)
        self.assertEqual(summary(l)["recorded"],0)
        pair["models"]["archived_daily"]["over15"]=.99
        self.assertEqual(capture_pairs(l,self.report,self.now),0)
        self.assertEqual(settle(paired_view(l),[self.row],self.now+timedelta(days=2)),1)
        d=summary(paired_view(l),PAIRED_MODELS)
        self.assertEqual(d["settled"],1)
        self.assertEqual(d["models"]["archived_daily"]["over15"],.25)
        self.assertEqual(d["models"]["fixed_blend"]["over15"],.0625)
        pair["baselineRecordedAt"]=(self.now-timedelta(days=1)).isoformat()
        self.assertEqual(capture_pairs(empty(),self.report,self.now),0)
        pair["baselineRecordedAt"]=self.now.isoformat()
        self.report["archivedBaselineComparison"]["pairs"]=[pair,pair]
        self.assertEqual(capture_pairs(empty(),self.report,self.now),0)
        self.report["archivedBaselineComparison"]["pairs"]=[pair]
        pair["models"]["fixed_blend"]["over15"]=.9
        self.assertEqual(capture_pairs(empty(),self.report,self.now),0)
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

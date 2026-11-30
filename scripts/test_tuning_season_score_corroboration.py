import unittest
from unittest.mock import patch
from tuning_season_score_corroboration import compare,TUNE_START,TEST_START,administrative_conflicts
class TuningTests(unittest.TestCase):
    def test_administrative_score_not_ordinary_agreement(self):
        row=dict(date="2024-08-27",home="cittadella",away="pisa",csvScore=[1,1],espnScore=[0,3])
        report={"identityDiagnostics":{"ita.2":{"conflictExamples":[row]}}}
        found=administrative_conflicts("ita.2",report)
        self.assertEqual(len(found),1)
        self.assertFalse(found[0]["ordinaryScoreAgreement"])
        self.assertFalse(found[0]["automaticOverride"])
        row["espnScore"]=[0,2]
        self.assertEqual(administrative_conflicts("ita.2",report),[])
        self.assertEqual(administrative_conflicts("esp.2",report),[])
    def test_warmup_and_tuning_boundaries(self):
        def row(day,h):
            return dict(league="sco.1",date=day,home=h,away="b",score=[1,0])
        prior=row("2024-06-30","a")
        first=row(TUNE_START,"c")
        last=row("2025-06-30","d")
        future=row(TEST_START,"e")
        def auditor(group,reader):
            self.assertTrue(all(TUNE_START<=r["date"]<TEST_START for r in group))
            return group[:1],dict(counts={"corroborated":min(len(group),1),
                "unmatched":max(0,len(group)-1)},requested=int(bool(group)),requestErrors=0)
        with patch("tuning_season_score_corroboration.prepare",return_value=[prior,first,last]) as prep:
            result=compare([prior,first,last,future],auditor=auditor)
        self.assertEqual(len(prep.call_args.args[0]),3)
        self.assertEqual(result["warmupRows"],1)
        self.assertEqual(result["rawCandidates"],2)
        self.assertEqual(result["tuningLabels"],{"candidates":2,"corroborated":1})
        self.assertFalse(result["refitted"])
        self.assertFalse(result["parametersReselected"])
        self.assertFalse(result["productionModelValidated"])
if __name__=="__main__":unittest.main()

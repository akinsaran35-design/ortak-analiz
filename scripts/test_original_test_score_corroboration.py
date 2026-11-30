import unittest
from unittest.mock import patch
from original_test_score_corroboration import compare,TEST_START,END
class TestWindowTests(unittest.TestCase):
    def test_original_test_window_excludes_later_window_and_prior_labels(self):
        def row(day,h):return dict(league="sco.1",date=day,home=h,away="b",score=[1,0])
        prior=row("2025-06-30","a")
        first=row(TEST_START,"c")
        last=row("2026-08-29","d")
        future=row(END.isoformat(),"e")
        def auditor(group,reader):
            self.assertTrue(all(TEST_START<=r["date"]<END.isoformat() for r in group))
            return group[:1],dict(counts={"corroborated":min(len(group),1),
                "unmatched":max(0,len(group)-1)},requested=int(bool(group)),requestErrors=0)
        with patch("original_test_score_corroboration.prepare",return_value=[prior,first,last]) as prep:
            result=compare([prior,first,last,future],auditor=auditor)
        self.assertEqual(len(prep.call_args.args[0]),3)
        self.assertEqual(result["warmupRows"],1)
        self.assertEqual(result["testLabels"],{"candidates":2,"corroborated":1})
        self.assertFalse(result["refitted"])
        self.assertFalse(result["prospectiveValidation"])
        self.assertTrue(result["repeatedHistoricalHoldout"])
if __name__=="__main__":unittest.main()

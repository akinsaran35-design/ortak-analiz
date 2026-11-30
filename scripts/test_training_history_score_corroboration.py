import unittest
from unittest.mock import patch
from training_history_score_corroboration import compare,START,STOP
class HistoryTests(unittest.TestCase):
    def test_training_labels_separate_from_warmup(self):
        def row(day,h):
            return dict(league="sco.1",date=day,home=h,away="b",score=[1,0])
        rows=[row(START.isoformat(),"a"),row("2024-06-01","c"),row(STOP.isoformat(),"d")]
        def auditor(group,reader):
            return group[:1],dict(counts={"corroborated":min(len(group),1),"unmatched":max(0,len(group)-1)},
                requested=int(bool(group)),requestErrors=0)
        with patch("training_history_score_corroboration.prepare",return_value=[rows[1]]):
            result=compare(rows,auditor=auditor)
        self.assertEqual(result["rawCandidates"],2)
        self.assertEqual(result["counts"]["corroborated"],1)
        self.assertEqual(result["trainingLabels"],{"candidates":1,"corroborated":0})
        self.assertFalse(result["refitted"])
        self.assertFalse(result["featureStatisticsIndependentlyVerified"])
        self.assertFalse(result["productionModelValidated"])
if __name__=="__main__":unittest.main()

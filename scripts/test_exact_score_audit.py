import copy
import unittest
from exact_score_audit import capture,summarize

class ExactScoreTest(unittest.TestCase):
    def test_capture_and_miss(self):
        f=capture({"expectedGoals":{"home":1.65,"away":2.11}})
        self.assertEqual(f["topScores"][0]["score"],[1,2])
        self.assertLess(sum(x["probability"] for x in f["topScores"]),.3)
        rows=[{"scoreForecast":f,"result":[3,4]},{"scoreForecast":f,"result":[1,2]},{"scoreForecast":f,"result":None},{"result":[1,0]}]
        s=summarize(rows)
        self.assertEqual((s["recorded"],s["settled"],s["pending"],s["missing"]),(3,2,1,1))
        self.assertEqual((s["top1Rate"],s["top3Rate"]),(50.,50.))
    def test_top3_only_and_tampering(self):
        f=capture({"expectedGoals":{"home":1.65,"away":2.11}})
        r={"scoreForecast":f,"result":f["topScores"][1]["score"]}
        self.assertEqual(summarize([r])["top3Rate"],100.)
        self.assertEqual(summarize([r])["top1Rate"],0.)
        bad=copy.deepcopy(r)
        bad["scoreForecast"]["topScores"][0]["probability"]=.99
        self.assertEqual(summarize([bad])["invalid"],1)
        self.assertIsNone(summarize([bad])["top1Rate"])
    def test_invalid(self):
        for v in [True,-1,float("nan"),None,11]:
            self.assertIsNone(capture({"expectedGoals":{"home":v,"away":1}}))
if __name__=="__main__":unittest.main()

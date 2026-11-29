import unittest
from datetime import date,timedelta
from ml_historical_research import compare,features
from team_strength_research import MODELS
class MLResearchTests(unittest.TestCase):
    def test_final_outcomes_do_not_change_selection(self):
        start=date(2021,7,1)
        rows=[(start+timedelta(days=i),{m:(1.+(i%5)*.1,1.+(i%7)*.1) for m in MODELS},i%4,(i+1)%3) for i in range(360)]
        validation=start+timedelta(days=120);test=start+timedelta(days=240)
        altered=[r if r[0]<test else (r[0],r[1],4,4) for r in rows]
        self.assertTrue((features(rows)==features(altered)).all())
        a=compare(rows,validation,test);b=compare(altered,validation,test)
        self.assertEqual(a["counts"],dict(training=120,selection=120,test=120))
        for m in a["markets"]:
            self.assertEqual(a["markets"][m]["selected"],b["markets"][m]["selected"])
            self.assertEqual(a["markets"][m]["selection"],b["markets"][m]["selection"])
        self.assertEqual(a["exactScore"]["selection"],b["exactScore"]["selection"])
        self.assertEqual(a["exactScore"]["selected"],b["exactScore"]["selected"])
    def test_empty(self):
        self.assertEqual(compare([],date(2024,7,1),date(2025,7,1))["status"],"insufficient_data")
if __name__=="__main__":unittest.main()

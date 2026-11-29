import unittest
from datetime import date,timedelta
from score_statistics_research import compare_scores
from team_strength_research import MODELS
class ScoreStatisticsTests(unittest.TestCase):
    def test_selection_independent_of_final_scores(self):
        d=date(2021,7,1)
        rows=[((d+timedelta(days=i),{m:(1.2+i%3*.1,1.1+i%5*.1) for m in MODELS},i%3,(i+1)%4),[i%5,None,.4]) for i in range(360)]
        v=d+timedelta(days=120);t=d+timedelta(days=240)
        a=compare_scores(rows,v,t)
        changed=[r if r[0][0]<t else ((r[0][0],r[0][1],5,5),r[1]) for r in rows]
        b=compare_scores(changed,v,t)
        self.assertEqual(a["selectionLogLoss"],b["selectionLogLoss"])
        self.assertEqual(a["selected"],b["selected"])
        self.assertEqual(a["counts"],dict(training=120,selection=120,test=120))
        self.assertEqual(b["final"]["legacy"]["top3Correct"],0)
    def test_empty(self):
        self.assertEqual(compare_scores([],date(2024,7,1),date(2025,7,1))["status"],"insufficient_data")
if __name__=="__main__":unittest.main()

import unittest
from datetime import date,timedelta
from team_strength_research import replay,compare,MODELS,probability

class StrengthTests(unittest.TestCase):
    def test_same_day_leakage_and_matching(self):
        d=date(2021,7,1)
        rows={(d+timedelta(days=i),"a","b"):(2,1) for i in range(60)}
        target=d+timedelta(days=60)
        rows[(target,"a","b")]=(0,0)
        before=replay(rows,target)
        rows[(target,"a","b")]=(8,8)
        after=replay(rows,target)
        self.assertEqual(len(before),1)
        self.assertEqual(before[0][1],after[0][1])
        self.assertEqual(set(before[0][1]),set(MODELS))
        self.assertEqual(before[0][1]["legacy"],(2.,1.))
        self.assertTrue(all(0<=probability(rates,i)<=1 for rates in before[0][1].values() for i in range(3)))
    def test_model_selection_does_not_see_final_scores(self):
        start=date(2021,7,1)
        rates=dict(legacy=(1.,1.),league_prior=(1.2,1.1),team_strength=(2.,1.),weighted_strength=(2.,2.),opponent_adjusted=(1.3,1.2),opponent_blend=(1.65,1.6))
        rows=[(start+timedelta(days=i),rates,i%3,(i+1)%3) for i in range(360)]
        validation=start+timedelta(days=120);test=start+timedelta(days=240)
        first=compare(rows,validation,test)
        changed=compare([r if r[0]<test else (r[0],r[1],5,5) for r in rows],validation,test)
        self.assertEqual(first["counts"],{"training":120,"selection":120,"test":120})
        for m in first["markets"]:
            self.assertEqual(first["markets"][m]["selected"],changed["markets"][m]["selected"])
            self.assertEqual(first["markets"][m]["selection"],changed["markets"][m]["selection"])
        self.assertEqual(first["exactScore"]["selected"],changed["exactScore"]["selected"])
        self.assertEqual(changed["exactScore"]["final"]["legacy"]["top3Correct"],0)
    def test_insufficient(self):
        self.assertEqual(compare([],date(2024,7,1),date(2025,7,1))["status"],"insufficient_data")
if __name__=="__main__":unittest.main()

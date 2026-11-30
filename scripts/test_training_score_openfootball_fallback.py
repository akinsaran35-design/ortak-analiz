import unittest,json
from training_score_openfootball_fallback import index,compare_unresolved
class AlternativeTests(unittest.TestCase):
    def test_agreement_conflict_duplicate_and_missing(self):
        day="2023-08-05"
        def row(h,a,s):return dict(league="ger.2",date=day,home=h,away=a,observedScore=s)
        def match(h,a,s):return dict(date=day,team1=h,team2=a,score={"ft":s})
        rows=[row("paderborn","b",[1,0]),row("c","d",[2,0]),row("e","f",[1,0]),row("g","h",[0,0])]
        payload={"matches":[match("SC Paderborn 07","B",[1,0]),match("C","D",[1,0]),match("E","F",[1,0]),match("E","F",[1,0])]}
        agreed,r=compare_unresolved(rows,index(json.dumps(payload).encode(),"ger.2"),"ger.2")
        self.assertEqual(agreed,rows[:1])
        self.assertEqual(r["counts"],dict(corroborated=1,conflict=1,ambiguous=1,unmatched=1))
    def test_exclude_non_full_time_and_wrong_date(self):
        raw={"matches":[dict(date="2024-07-01",team1="A",team2="B",score={"ft":[2,1]}),
                        dict(date="2023-08-05",team1="A",team2="B",score=[2,1])]}
        r=index(json.dumps(raw).encode(),"ger.2")
        self.assertEqual(list(r.values()),[[None]])
if __name__=="__main__":unittest.main()

import unittest,json
from training_score_openfootball_fallback import index,compare_unresolved,SEASON_URLS,alternative_key,historical_final_score
class AlternativeTests(unittest.TestCase):
    def test_published_season_endpoints_and_alias(self):
        self.assertEqual(SEASON_URLS["ger.2"],"https://openfootball.github.io/deutschland/2023-24_2-bundesliga2.json")
        self.assertEqual(SEASON_URLS["sco.1"],"https://openfootball.github.io/europe/scotland_2023-24_sco1.json")
        self.assertEqual(alternative_key("ger.2","2023-07-28","Hamburger SV","FC Schalke 04"),
                         ("2023-07-28","hamburg sv","schalke 04"))
        self.assertEqual(alternative_key("sco.1","2023-08-05","Celtic FC","Ross County FC"),
                         ("2023-08-05","celtic","ross county"))
    def test_reviewed_german_aliases(self):
        for source,expected in (("SV 07 Elversberg","sv elversberg"),
                                ("Hertha BSC","hertha berlin"),
                                ("1. FC Kaiserslautern","kaiserslautern"),
                                ("Eintracht Braunschweig","tsv eintracht braunschweig")):
            self.assertEqual(alternative_key("ger.2","2023-08-05",source,"B")[1],expected)
    def test_agreement_conflict_duplicate_and_missing(self):
        day="2023-08-05"
        def row(h,a,s):return dict(league="ger.2",date=day,home=h,away=a,observedScore=s)
        def match(h,a,s):return dict(date=day,team1=h,team2=a,score={"ft":s})
        rows=[row("paderborn","b",[1,0]),row("c","d",[2,0]),row("e","f",[1,0]),row("g","h",[0,0])]
        payload={"matches":[match("SC Paderborn 07","B",[1,0]),match("C","D",[1,0]),match("E","F",[1,0]),match("E","F",[1,0])]}
        agreed,r=compare_unresolved(rows,index(json.dumps(payload).encode(),"ger.2"),"ger.2")
        self.assertEqual(agreed,rows[:1])
        self.assertEqual(r["counts"],dict(corroborated=1,conflict=1,ambiguous=1,unmatched=1))
        self.assertEqual(len(r["residualFixtures"]),3)
        self.assertEqual(r["residualFixtures"][-1]["missingReferenceTeams"],["g","h"])
        self.assertFalse(r["residualFixtures"][-1]["exactIdentityPresent"])
    def test_reviewed_goalless_draw_format(self):
        for code in ("ger.2","sco.1"):
            self.assertEqual(historical_final_score({"score":[0,0]},code),[0,0])
            self.assertEqual(historical_final_score({"score":{"ft":[2,1]}},code),[2,1])
            for bad in ([1,0],[False,0],["0","0"],[0],None,{"ht":[0,0]}):
                self.assertIsNone(historical_final_score({"score":bad},code))
        self.assertIsNone(historical_final_score({"score":[0,0]},"en.1"))
        raw={"matches":[dict(date="2023-08-05",team1="Livingston FC",team2="Aberdeen FC",score=[0,0])]}
        candidate=dict(date="2023-08-05",home="livingston",away="aberdeen",observedScore=[0,0])
        agreed,report=compare_unresolved([candidate],index(json.dumps(raw).encode(),"sco.1"),"sco.1")
        self.assertEqual(agreed,[candidate])
        self.assertEqual(report["counts"],{"corroborated":1})
        candidate["observedScore"]=[1,0]
        self.assertEqual(compare_unresolved([candidate],index(json.dumps(raw).encode(),"sco.1"),"sco.1")[1]["counts"],{"conflict":1})
    def test_exclude_non_full_time_and_wrong_date(self):
        raw={"matches":[dict(date="2024-07-01",team1="A",team2="B",score={"ft":[2,1]}),
                        dict(date="2023-08-05",team1="A",team2="B",score=[2,1])]}
        r=index(json.dumps(raw).encode(),"ger.2")
        self.assertEqual(list(r.values()),[[None]])
if __name__=="__main__":unittest.main()

import unittest
from datetime import date,timedelta
from statsbomb_xg_research import shot_xg,replay,evaluate,build,MIN_TEST,MAX_EVENTS,MIN_LEAGUE_TEST
class XGTests(unittest.TestCase):
    def test_xg_validation(self):
        def shot(i,team,v,period=1):return dict(id=i,type={"name":"Shot"},team={"id":team},period=period,shot={"statsbomb_xg":v})
        events=[shot("a",1,.3),shot("b",2,.4),shot("c",1,.9,5)]
        self.assertEqual(shot_xg(events,1,2),(.3,.4))
        self.assertIsNone(shot_xg(events+[shot("d",1,None)],1,2))
        self.assertIsNone(shot_xg(events+[events[0]],1,2))
        self.assertIsNone(shot_xg([],1,2))
    def test_prior_only(self):
        d=date(2022,1,1)
        rows=[(d+timedelta(days=i),i,1,2,2,1,(1.5,.8)) for i in range(6)]
        a=replay(rows)
        self.assertEqual(len(a),1)
        changed=rows[:-1]+[(*rows[-1][:-1],(9.,9.))]
        self.assertEqual(a,replay(changed))
        self.assertEqual(evaluate(a)["status"],"insufficient_data")
    def test_all_goals_baseline_and_same_day_isolation(self):
        d=date(2022,1,1)
        rows=[(d+timedelta(days=i),i+1,1,2,1,0,(1.,.5)) for i in range(5)]
        rows.append((d+timedelta(days=5),6,1,2,5,0,None))
        rows.append((d+timedelta(days=6),7,1,2,0,0,(.1,.1)))
        a=replay(rows)
        self.assertEqual(a[-1][1][0],1.)
        self.assertGreater(a[-1][6][0],a[-1][1][0])
        changed=rows[:-1]+[(*rows[-1][:-3],9,9,(9.,9.))]
        self.assertEqual(a[-1][1:4],replay(changed)[-1][1:4])
        self.assertEqual(a[-1][6],replay(changed)[-1][6])
        report=evaluate(a*MIN_TEST)
        self.assertIn("all_goals_baseline",report["models"])
        self.assertIn("fixed_blend",report["pairedAgainstAllGoals"])
        self.assertIn("all_goals_xg_blend",report["models"])
        self.assertIn("all_goals_xg_blend",report["pairedAgainstAllGoals"])
        self.assertIn("prior_xg",report["pairedAgainstMatchedGoals"])
        self.assertEqual(report["fixedAllGoalsXgWeight"],.5)
        self.assertFalse(report["automaticApproval"])
    def test_all_goals_xg_blend_preserves_full_history(self):
        d=date(2022,1,1)
        # Matched goals differ from all available goals; the new blend must use the latter.
        rows=[(d+timedelta(days=i),(1.,1.),(2.,2.),(1.5,1.5),2,1,(2.,2.))
              for i in range(10)]
        report=evaluate(rows,minimum=1)
        self.assertEqual(report["models"]["all_goals_xg_blend"],report["models"]["prior_xg"])
        self.assertNotEqual(report["models"]["all_goals_xg_blend"],report["models"]["fixed_blend"])
        self.assertEqual(report["pairedAgainstAllGoals"]["all_goals_xg_blend"]["over25"]["meanImprovement"],0)
        self.assertFalse(report["productionModelValidated"])
    def test_male_cohort_excludes_partial_and_other_groups(self):
        calls=[]
        def getter(url):
            calls.append(url)
            if url.endswith("competitions.json"):
                return [dict(competition_id=cid,season_id=27,season_name="2015/2016",competition_gender=gender)
                        for cid,gender in ((2,"male"),(7,"female"),(11,"male"),(44,"male"))]
            if "/matches/" in url:
                cid=int(url.split("/")[-2])
                pairs=[(h,a) for h in range(1,21) for a in range(1,21) if h!=a]
                if cid==11:pairs=pairs[:100]
                return [dict(match_date=(date(2015,8,1)+timedelta(days=j//10)).isoformat(),match_id=cid*1000+j,
                             home_team={"home_team_id":h},away_team={"away_team_id":a},home_score=1,away_score=0)
                        for j,(h,a) in enumerate(pairs)]
            return []
        report=build(getter,male_only=True)
        self.assertEqual(report["cohort"],"male_domestic_2015_16")
        self.assertEqual(len(report["coverage"]),1)
        self.assertEqual(report["coverage"][0]["matches"],380)
        self.assertEqual(len(report["leagueSeasonEvidence"]),1)
        self.assertEqual(report["leagueSeasonEvidence"][0]["comparison"]["status"],"insufficient_data")
        self.assertFalse(report["independentValidation"])
        self.assertFalse(report["completeMaleCohort"])
        self.assertEqual(report["excludedGroups"][0]["reason"],"incomplete_round_robin")
        self.assertFalse(any("/matches/7/" in u or "/matches/44/" in u for u in calls))
    def test_league_evidence_threshold_and_no_approval(self):
        d=date(2022,1,1)
        rows=[(d+timedelta(days=i),i,1,2,2,1,(1.5,.8)) for i in range(MIN_LEAGUE_TEST+5)]
        replayed=replay(rows)
        self.assertEqual(len(replayed),MIN_LEAGUE_TEST)
        self.assertEqual(evaluate(replayed)["status"],"insufficient_data")
        result=evaluate(replayed,minimum=MIN_LEAGUE_TEST)
        self.assertEqual(result["tested"],MIN_LEAGUE_TEST)
        self.assertEqual(result["status"],"research_only")
        self.assertIn("prior_xg",result["pairedAgainstAllGoals"])
        self.assertFalse(result["automaticApproval"])
        self.assertFalse(result["productionModelValidated"])
    def test_budget_and_cross_season_duplicates(self):
        def getter(url):
            if url.endswith("competitions.json"):
                return [dict(competition_id=i,season_id=1,season_name="2025",competition_gender="male") for i in (1,2)]
            if "/matches/" in url:
                return [dict(match_date=(date(2024,1,1)+timedelta(days=j)).isoformat(),match_id=j+1,home_team={"home_team_id":1},away_team={"away_team_id":2},home_score=1,away_score=0) for j in range(100)]
            return [dict(id="s",type={"name":"Shot"},team={"id":1},period=1,shot={"statsbomb_xg":.5})]
        report=build(getter)
        self.assertEqual(len(report["coverage"]),1)
        self.assertEqual(sum(c["matches"] for c in report["coverage"]),100)
        self.assertEqual(report["eventRequestLimit"],MAX_EVENTS)
        self.assertEqual(report["minimumTestMatches"],MIN_TEST)
        self.assertEqual(report["comparison"]["status"],"insufficient_data")
if __name__=="__main__":unittest.main()


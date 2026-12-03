import unittest
from four_source_intake import observation,summarize,xgmind
from four_source_intake import identity_history_audit
from four_source_intake import xgmind_replay
from four_source_intake import SHOT_FIELDS,shot_metrics,shot_history_research
class IntakeTest(unittest.TestCase):
    def test_shot_metric_guards_and_history(self):
        v=dict.fromkeys(SHOT_FIELDS,0)
        v.update(xg=1,npxg=1,shots_on_target=2,big_chances=1)
        m=shot_metrics(v)
        self.assertEqual(m["xgPerShot"],.5)
        self.assertIsNone(shot_metrics(dict(v,big_chances_missed=2)))
        self.assertIsNone(shot_metrics(dict(v,npxg=2)))
        self.assertIsNone(shot_metrics(dict(v,shots_on_target=None)))
        zero=shot_metrics(dict(dict.fromkeys(SHOT_FIELDS,0),xg=0))
        self.assertIsNone(zero["xgPerShot"])
        rows=[]
        for i in range(1,7):
            r=observation("openplay",i,f"2025-01-{i:02d}","A","B",1,1)
            r.update(competition="L",homeId=101,awayId=102,score=[1,1],homeShotMetrics=m,awayShotMetrics=m)
            rows.append(r)
        d=shot_history_research(rows)
        self.assertEqual(d["coverage"]["matched"],1)
        self.assertEqual(d["coverage"]["completePriorShotQuality"],1)
        self.assertAlmostEqual(d["markets"]["over15"]["xg"],d["markets"]["over15"]["npxg"])
        self.assertFalse(d["bigChancesModelTested"])
        rows[-1]["homeShotMetrics"]=None
        self.assertEqual(shot_history_research(rows)["coverage"]["matched"],0)

    def test_similarity_pool_is_strictly_earlier_and_same_competition(self):
        rows=[]
        for i in range(1,8):
            for pair in (("A","B"),("C","D")):
                r=observation("xgmind",f"{i}-{pair[0]}",f"2025-01-{i:02d}",*pair,1,1)
                r.update(competition="L",score=[1,1])
                rows.append(r)
        d=xgmind_replay(rows,similarity_k=1)["similarityComparison"]
        self.assertEqual(d["matched"],2)
        self.assertEqual(d["excludedInsufficientNeighbors"],2)
        self.assertAlmostEqual(d["markets"]["over15"]["goalXgKnn"],1/9)
        self.assertAlmostEqual(d["markets"]["over25"]["xgKnn"],1/9)
        for r in rows:
            if r["date"]=="2025-01-07":r["competition"]="OTHER"
        d=xgmind_replay(rows,similarity_k=1)["similarityComparison"]
        self.assertEqual(d["matched"],0)
        self.assertIsNone(d["markets"]["over15"]["xgKnn"])

    def test_venue_comparison_matched_cohort_no_same_day_history(self):
        rows=[]
        for i in range(1,7):
            r=observation("xgmind",i,f"2025-01-{i:02d}","A","B",1,1)
            r.update(competition="L",score=[1,1])
            rows.append(r)
        d=xgmind_replay(rows)
        v=d["venueComparison"]
        self.assertEqual(v["matched"],1)
        self.assertEqual(v["excludedInsufficientVenueHistory"],0)
        self.assertTrue(v["identicalEvaluationCohort"])
        self.assertAlmostEqual(v["markets"]["over15"]["xg"],v["markets"]["over15"]["venueXg"])
        for i,r in enumerate(rows):
            if i%2==0:r["home"],r["away"]=r["away"],r["home"]
        d=xgmind_replay(rows)
        self.assertEqual(d["matched"],1)
        self.assertEqual(d["venueComparison"]["matched"],0)
        self.assertEqual(d["venueComparison"]["excludedInsufficientVenueHistory"],1)
        self.assertIsNone(d["venueComparison"]["markets"]["over15"]["venueXg"])

    def test_openplay_replay_uses_provider_ids_not_changing_labels(self):
        rows=[]
        for i in range(1,7):
            r=observation("openplay",i,f"2025-01-{i:02d}",f"A{i}","B",1,1)
            r.update(competition="L",homeId=101,awayId=102,score=[1,1])
            rows.append(r)
        d=xgmind_replay(rows,use_source_ids=True)
        self.assertEqual(d["matched"],1)
        self.assertTrue(d["sourceTeamIdsUsed"])
        self.assertFalse(d["scoreIndependentlyVerified"])
        self.assertEqual(xgmind_replay(rows)["matched"],0)
        rows[-1]["homeId"]=None
        self.assertEqual(xgmind_replay(rows,use_source_ids=True)["matched"],0)

    def test_xg_replay_uses_only_prior_dates_and_matched_inputs(self):
        rows=[]
        for i in range(1,7):
            r=observation("xgmind",i,f"2025-01-{i:02d}","A","B",1,1)
            r.update(competition="L",score=[1,1])
            rows.append(r)
        d=xgmind_replay(rows)
        self.assertEqual(d["matched"],1)
        self.assertEqual(d["insufficientHistory"],5)
        self.assertAlmostEqual(d["markets"]["over15"]["goal"],d["markets"]["over15"]["xg"])
        self.assertFalse(d["productionModelValidated"])
        rows[-1]["xgHome"]=None
        self.assertEqual(xgmind_replay(rows)["matched"],0)

    def test_identity_and_history_audit(self):
        a=[observation("a",i,f"2025-01-{i:02d}","A","B",1,2) for i in range(1,7)]
        b=[observation("b",1,"2025-01-06"," a ","b",3,4)]
        d=identity_history_audit({"a":a,"b":b})
        self.assertEqual(d["candidateOverlapGroups"],{"a + b":1})
        self.assertEqual(d["sourceHistoryCoverage"]["a"]["priorFiveBothTeams"],1)
        self.assertEqual(d["sourceHistoryCoverage"]["a"]["priorFiveBothVenues"],1)
        self.assertEqual(d["sourceHistoryCoverage"]["b"]["priorFiveBothTeams"],0)
        self.assertFalse(d["crossProviderIdentityVerified"])
        self.assertFalse(d["xgAveraged"])
        duplicate=observation("a",99,"2025-01-06","A","B",1,2)
        d=identity_history_audit({"a":a+[duplicate],"b":b})
        self.assertEqual(d["ambiguousIdentityGroups"],1)
        self.assertEqual(d["candidateOverlapGroups"],{})
        self.assertEqual(d["sourceHistoryCoverage"]["a"]["ambiguousSameDayExcluded"],2)
        self.assertEqual(d["sourceHistoryCoverage"]["a"]["priorFiveBothTeams"],0)

    def test_missing_not_zero(self):
        a=observation("x","1","2026-01-01","A","B","",0)
        self.assertIsNone(a["xgHome"])
        self.assertEqual(a["xgAway"],0)
        self.assertEqual(summarize([a])["pairedXg"],0)
        with self.assertRaises(ValueError):summarize([a,a])
    def test_invalid(self):
        for v in ("nan",-1,True):
            with self.assertRaises(ValueError):observation("x","1","2026-01-01","A","B",v,1)
    def test_parquet_date_normalization(self):
        from datetime import datetime,date
        for day in (datetime(2026,1,1,12),date(2026,1,1),"2026-01-01T12:00:00"):
            self.assertEqual(observation("x",1,day,"A","B",1,0)["date"],"2026-01-01")
        with self.assertRaises(ValueError):observation("x",1,"not-a-date","A","B",1,0)
    def test_csv(self):
        raw=b"match_id,match_date,home_team,away_team,xg_home,xg_away\n1,2026-01-01,A,B,1.5,0.4\n"
        self.assertEqual(summarize(xgmind(lambda url:raw))["pairedXg"],1)
if __name__=="__main__":unittest.main()

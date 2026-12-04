import unittest
from four_source_intake import observation,summarize,xgmind
from four_source_intake import identity_history_audit
from four_source_intake import xgmind_replay
from four_source_intake import attack_metrics,attack_history,ATTACK_FIELDS
from four_source_intake import shot_quality_replay
from four_source_intake import shot_split,shot_split_coverage
from four_source_intake import discipline_metrics,referee_history_coverage
from four_source_intake import referee_card_replay
from four_source_intake import lineup_history_coverage
from four_source_intake import player_metrics,player_performance_coverage
class IntakeTest(unittest.TestCase):
    def test_player_performance_coverage(self):
        v=dict(xg=.3,npxg=.3,xa=.2,shots=2,shots_on_target=1,goals=0,key_passes=1,minutes_played=90)
        self.assertIsNone(player_metrics(dict(v,npxg=.5)))
        self.assertIsNone(player_metrics(dict(v,xa=None)))
        self.assertIsNone(player_metrics(dict(v,shots_on_target=3)))
        matches=[];rows=[]
        for i in range(1,7):
            matches.append(dict(sourceMatchId=str(i),date=f"2025-01-{i:02d}",competition="L",homeId=1,awayId=2))
            for side,tid,opp in (("home",1,2),("away",2,1)):
                for p in range(11):
                    rows.append(dict(v,match_id=i,side=side,team_id=tid,opponent_id=opp,player_id=tid*100+p,is_starter=True))
        d=player_performance_coverage(matches,rows)
        self.assertEqual(d["coverage"]["completeStarterPairs"],6)
        self.assertEqual(d["coverage"]["priorFiveStarterXgXa"],1)
        self.assertEqual(d["uniquePlayerIdsWithHistory"],22)
        self.assertFalse(d["starterAvailabilityBeforeKickoffVerified"])
        d=player_performance_coverage(matches,rows+[dict(rows[-1])])
        self.assertEqual(d["coverage"]["completeStarterPairs"],5)
        self.assertEqual(d["coverage"]["priorFiveAllStarters"],0)
        self.assertEqual(d["coverage"]["duplicatePlayerRows"],1)
        self.assertEqual(player_performance_coverage([],[])["coverage"]["priorFiveAllStarters"],0)

    def test_lineup_history_coverage(self):
        matches=[];squads=[]
        for i in range(1,7):
            matches.append(dict(sourceMatchId=str(i),date=f"2025-01-{i:02d}",competition="L",homeId=1,awayId=2,homeFormation="4231",awayFormation="433"))
            for side,tid,opp in (("home",1,2),("away",2,1)):
                for p in range(11):
                    squads.append(dict(match_id=i,side=side,team_id=tid,opponent_id=opp,player_id=tid*100+p,is_starter=True,played=True,minutes_played=90))
        d=lineup_history_coverage(matches,squads)
        self.assertEqual(d["coverage"]["completeStartingElevens"],6)
        self.assertEqual(d["coverage"]["priorFiveAppearancesAllStarters"],1)
        self.assertEqual(d["coverage"]["priorStartingEleven"],5)
        self.assertEqual(d["meanReturningStartersPerTeam"],11)
        self.assertEqual(d["uniquePlayedPlayerIds"],22)
        self.assertFalse(d["injuryOrSuspensionInferred"])
        d=lineup_history_coverage(matches,squads+[dict(squads[-1])])
        self.assertEqual(d["coverage"]["completeStartingElevens"],5)
        self.assertEqual(d["coverage"]["priorFiveAppearancesAllStarters"],0)
        self.assertIsNone(lineup_history_coverage([],[])["meanReturningStartersPerTeam"])

    def test_referee_card_replay_strict_prior_dates(self):
        d=dict(yellow_cards=2,second_yellows=1,red_cards=0,fouls_committed=10)
        rows=[dict(date=f"2025-01-{i:02d}",competition="L",homeId=1,awayId=2,refereeId=10,homeDiscipline=d,awayDiscipline=d) for i in range(1,7)]
        rows[-1]["homeDiscipline"]=dict(d,yellow_cards=4)
        out=referee_card_replay(rows)
        self.assertEqual(out["coverage"]["matched"],1)
        self.assertEqual(out["meanAbsoluteError"],{"teamOnly":2.0,"refereeOnly":2.0,"equalBlend":2.0})
        self.assertFalse(out["refereeAssignmentAvailableBeforeKickoffVerified"])
        self.assertEqual(referee_card_replay(rows+[dict(rows[-1])])["coverage"]["matched"],0)
        self.assertIsNone(referee_card_replay([])["meanAbsoluteError"]["teamOnly"])
        rows[-1]["refereeId"]=11
        self.assertEqual(referee_card_replay(rows)["coverage"]["matched"],0)

    def test_referee_history_prior_dates_and_missingness(self):
        d=discipline_metrics(dict(yellow_cards=2,second_yellows=1,red_cards=0,fouls_committed=10))
        self.assertEqual(d["second_yellows"],1)
        self.assertIsNone(discipline_metrics(dict(d,red_cards=None)))
        self.assertIsNone(discipline_metrics(dict(d,yellow_cards=1.5)))
        rows=[dict(date=f"2025-01-{i:02d}",competition="L",refereeId=10,homeDiscipline=d,awayDiscipline=d) for i in range(1,7)]
        report=referee_history_coverage(rows)
        self.assertEqual(report["coverage"]["priorFive"],1)
        self.assertEqual(report["uniqueRefereeIds"],1)
        self.assertFalse(report["predictiveModelTested"])
        self.assertEqual(referee_history_coverage(rows+[dict(rows[-1])])["coverage"]["priorFive"],0)
        self.assertEqual(referee_history_coverage([])["coverage"]["priorFive"],0)
        rows[-1]["refereeId"]=None
        self.assertEqual(referee_history_coverage(rows)["coverage"]["validRefereeId"],5)

    def test_shot_split_coverage(self):
        row=dict(shots=10,shots_on_target=4,shots_off_target=3,shots_blocked=3,shots_inside_box=7,shots_outside_box=3)
        s=shot_split(row)
        self.assertTrue(s["outcomeCountsReconcile"])
        self.assertTrue(s["locationCountsReconcile"])
        self.assertFalse(shot_split(dict(row,shots_outside_box=2))["locationCountsReconcile"])
        self.assertIsNone(shot_split(dict(row,shots_off_target=None)))
        self.assertIsNone(shot_split(dict(row,shots_blocked=11)))
        d=shot_split_coverage([dict(homeShotSplit=s,awayShotSplit=s),dict(homeShotSplit=s)])
        self.assertEqual(d["paired"],1)
        self.assertEqual(d["missingOrInvalid"],1)
        self.assertEqual(d["pairedOutcomeCountsReconcile"],1)
        self.assertEqual(shot_split_coverage([])["paired"],0)

    def test_shot_quality_replay_reports_zero_counts(self):
        empty=shot_quality_replay([])
        self.assertEqual(empty["coverage"]["matched"],0)
        self.assertIsNone(empty["markets"]["over15"]["npxg"])
        rows=[]
        for i in range(1,7):
            r=observation("openplay",i,f"2025-01-{i:02d}","A","B",1,1)
            r.update(competition="L",homeId=101,awayId=102,score=[1,1],
                homeAttack={"shots":2,"npxg":1},awayAttack={"shots":2,"npxg":1})
            rows.append(r)
        d=shot_quality_replay(rows)
        self.assertEqual(d["coverage"]["matched"],1)
        self.assertEqual(d["coverage"]["completePriorShotQuality"],1)
        self.assertAlmostEqual(d["markets"]["over15"]["xg"],d["markets"]["over15"]["npxg"])
        rows[-1]["homeAttack"]=None
        self.assertEqual(shot_quality_replay(rows)["coverage"]["matched"],0)
        rows[0]["homeAttack"]={"shots":0,"npxg":0}
        self.assertEqual(shot_quality_replay(rows)["coverage"]["pairedXgPerShot"],4)

    def test_attack_metrics_and_prior_features(self):
        raw=dict.fromkeys(ATTACK_FIELDS,1)
        raw["xg"]=1
        metrics=attack_metrics(raw)
        self.assertIsNotNone(metrics)
        self.assertIsNone(attack_metrics(dict(raw,shots_on_target=2)))
        self.assertIsNone(attack_metrics(dict(raw,npxg=2)))
        rows=[]
        for i in range(1,7):
            r=observation("openplay",i,f"2020-01-{i:02d}","A","B",1,1)
            r.update(competition="L",homeId=1,awayId=2,score=[1,1],homeAttack=metrics,awayAttack=metrics)
            rows.append(r)
        examples,d=attack_history(rows)
        self.assertEqual(d["eligible"],1)
        self.assertEqual(d["completeAttackPairs"],6)
        before=examples[0][2]
        rows[-1]["homeAttack"]=dict(metrics,big_chances=0)
        self.assertEqual(attack_history(rows)[0][0][2],before)
        rows[-1]["homeAttack"]=None
        self.assertEqual(attack_history(rows)[1]["eligible"],0)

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
    def test_recent_attack_ablation_has_fixed_season_boundary(self):
        from four_source_intake import recent_attack_ablation
        from datetime import date
        width=4+2*len(ATTACK_FIELDS)+1
        def row(day,i):
            v=tuple(float((j+i)%7) for j in range(width*2))
            return (day,(),v,(i%2==0,i%3==0,i%4==0))
        train=[row("2024-08-01",i) for i in range(110)]
        test=[row("2025-08-01",i) for i in range(110)]
        as_of=date(2026,12,4)
        extra=[row("2023-08-01",0),row("2026-08-01",0)]
        r=recent_attack_ablation(train+test+extra,as_of)
        self.assertEqual((r["train"],r["test"]),(110,110))
        self.assertEqual(r["status"],"evaluated")
        self.assertEqual(r["featureCounts"]["goalsXg"],8)
        self.assertEqual(r["featureCounts"]["allAttack"],width*2)
        self.assertEqual(set(r["markets"]["btts"]),set(r["featureCounts"]))
        self.assertTrue(all(v["n"]==110 for v in r["markets"]["over25"].values()))
        self.assertFalse(r["productionModelValidated"])
        self.assertEqual(recent_attack_ablation(train,as_of)["status"],"insufficient_sample")

if __name__=="__main__":unittest.main()

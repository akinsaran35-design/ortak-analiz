import unittest
from datetime import date,datetime,timedelta
from unittest.mock import patch
from current_season_xg_preflight import audit,build,TR

class PreflightTests(unittest.TestCase):
    def test_history_cutoff_and_schedule(self):
        now=datetime(2026,12,1,12,tzinfo=TR)
        rows={(date(2026,11,10)+timedelta(days=i*3),"arsenal","chelsea"):(i+1,1,0,(1.,.5)) for i in range(5)}
        rows[(now.date(),"arsenal","chelsea")]=(100,9,9,(9.,9.))
        reference=[dict(date=k[0].isoformat(),home=k[1],away=k[2],score=[1,0]) for k in rows if k[0]<now.date()]
        fixture=dict(eventId="10",date="2026-12-02",home="arsenal",away="chelsea")
        def batches(code,day,now,reader):
            return ([fixture] if day==date(2026,12,2) else []),None
        with patch("current_season_xg_preflight.parse",return_value=(rows,{})),patch("current_season_xg_preflight.fetch_season",return_value=(reference,{"error":None})),patch("current_season_xg_preflight.fixture_batch",side_effect=batches):
            report=audit("en.1",2026,now,lambda _:b"x")
            self.assertEqual(report["status"],"coverage_passed")
            self.assertEqual(report["priorXgSourceRows"],5)
            self.assertEqual(report["eligibleFixtures"],1)
        with patch("current_season_xg_preflight.parse",return_value=(rows,{})),patch("current_season_xg_preflight.fetch_season",return_value=(reference+[dict(date="2026-11-30",home="everton",away="fulham",score=[1,0])],{"error":None})),patch("current_season_xg_preflight.fixture_batch") as batch:
            self.assertEqual(audit("en.1",2026,now,lambda _:b"x")["status"],"coverage_gate_failed")
            batch.assert_not_called()
    def test_alternative_parser_and_source_isolation(self):
        from current_season_xg_preflight import parse_alternate,ALTERNATE_URL
        header="match_id,match_date,league,home_team,away_team,home_score,away_score,xg_home,xg_away,data_provider\n"
        raw=(header+"1,2026-11-20,Premier League,Arsenal,Chelsea,1,0,1.2,0.4,source\n"
             +"2,2026-11-21,Premier League,Fulham,Everton,2,1,1.1,0.8,source\n"
             +"3,2026-11-21,Premier League,Fulham,Everton,2,1,1.1,0.8,source\n"
             +"4,2025-11-21,Premier League,Arsenal,Chelsea,1,0,1,1,source\n").encode()
        rows,counts=parse_alternate(raw,"en.1",2026)
        self.assertEqual(len(rows),1)
        self.assertEqual(next(iter(rows.values()))[3],(1.2,.4))
        self.assertEqual(counts["ambiguous"],2)
        now=datetime(2026,12,1,12,tzinfo=TR)
        def fake(code,year,now,reader,alternate=False,sportmonks=False):
            return dict(league=code,status="coverage_passed" if alternate and code=="en.1" else "source_error",
                        eligibleFixtures=3 if alternate and code=="en.1" else 0,
                        scoreAgreement=10 if alternate and code=="en.1" else 0)
        with patch("current_season_xg_preflight.audit",side_effect=fake):
            result=build(now,lambda _:raw)
        self.assertEqual(result["coveragePassed"],1)
        self.assertEqual(result["eligibleFutureFixtures"],3)
        self.assertEqual(result["priorScoreAgreement"],10)
        self.assertEqual(len(result["primaryCohorts"]),5)
        self.assertEqual(len(result["alternativeCohorts"]),5)
        self.assertFalse(result["sourceMixing"])
    def test_extra_leagues_and_reference_gaps(self):
        from current_season_xg_preflight import reference_gaps,EXTRA_LEAGUES
        d=date(2026,11,20)
        rows={(d,"arsenal","chelsea"):(1,1,0,None)}
        ref=[dict(date=d.isoformat(),home="arsenal",away="chelsea",score=[1,0]),
             dict(date=d.isoformat(),home="everton",away="fulham",score=[0,0])]
        self.assertEqual(reference_gaps(rows,ref,"en.1")["counts"],
                         {"missing_xg_pair":1,"missing_source_fixture":1})
        now=datetime(2026,12,1,12,tzinfo=TR)
        calls=[]
        def fake(code,year,now,reader,alternate=False,sportmonks=False):
            calls.append((code,alternate))
            ready=code=="tr.1" and alternate
            return dict(league=code,status="coverage_passed" if ready else "source_error",
                        eligibleFixtures=2 if ready else 0)
        with patch("current_season_xg_preflight.audit",side_effect=fake):
            report=build(now,lambda _:b"x")
        self.assertEqual(set(x["league"] for x in report["additionalLeagueCohorts"]),set(EXTRA_LEAGUES))
        self.assertTrue(all((code,True) in calls for code in EXTRA_LEAGUES))
        self.assertEqual(report["additionalCoveragePassed"],1)
        self.assertEqual(report["additionalEligibleFixtures"],2)
        self.assertEqual(report["coveragePassed"],0)
        self.assertFalse(report["productionModelValidated"])
    def test_current_export_probe(self):
        from current_season_xg_preflight import probe_current_export
        requested=[]
        def reader(url):
            requested.append(url)
            return b"id,date,home,away,xg\n1,2026-11-20,A,B,1.2\n"
        r=probe_current_export("it.1",2026,reader)
        self.assertEqual(requested,["https://www.xgtables.io/data/v1/serie-a/2026/fixtures.csv"])
        self.assertEqual(r["status"],"schema_observed")
        self.assertEqual(r["structuralRows"],1)
        self.assertFalse(r["admittedToModel"])
        self.assertEqual(probe_current_export("it.1",2026,lambda _:b"a,b,c,d,e\n1,2\n")["status"],"invalid_csv")
        self.assertEqual(probe_current_export("it.1",2026,lambda _:b"a,a,c,d,e\n")["status"],"source_error")
    def test_sportmonks_completed_and_quality_gate(self):
        from current_season_xg_preflight import parse_sportmonks
        header="fixture_id,date,phase,state_id,home_id,away_id,home,away,home_goals,away_goals,home_goals_90,away_goals_90,home_xg,away_xg,awarded_winner,result_note,team_xg_source\n"
        valid="1,2026-11-20,league,5,10,11,Arsenal,Chelsea,2,0,2,0,1.5,0.4,,,Sportmonks\n"
        future="2,2026-12-20,league,1,10,11,Arsenal,Chelsea,,,,,,,,,Sportmonks\n"
        missing="3,2026-11-21,league,5,12,13,Fulham,Everton,1,1,1,1,NaN,0.8,,,Sportmonks\n"
        awarded="4,2026-11-22,league,5,12,13,Fulham,Everton,3,0,3,0,1,0,home,,Sportmonks\n"
        dup="5,2026-11-23,league,5,12,13,Fulham,Everton,1,1,1,1,1,1,,,Sportmonks\n"
        raw=(header+valid+future+missing+awarded+dup+dup).encode()
        rows,counts=parse_sportmonks(raw,"en.1",2026)
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[(date(2026,11,20),"arsenal","chelsea")][3],(1.5,0.4))
        self.assertIsNone(rows[(date(2026,11,21),"fulham","everton")][3])
        self.assertEqual(counts["not_regular_finished"],1)
        self.assertEqual(counts["flagged_result"],1)
        self.assertEqual(counts["ambiguous"],2)
        now=datetime(2026,12,1,12,tzinfo=TR)
        ref=[dict(date="2026-11-20",home="arsenal",away="chelsea",score=[2,0]),
             dict(date="2026-11-21",home="fulham",away="everton",score=[1,1])]
        with patch("current_season_xg_preflight.fetch_season",return_value=(ref,{"error":None})),patch("current_season_xg_preflight.fixture_batch") as batch:
            r=audit("en.1",2026,now,lambda _:raw,sportmonks=True)
            self.assertEqual(r["scoreAgreement"],2)
            self.assertEqual(r["reportedXgPairs"],1)
            self.assertEqual(r["status"],"coverage_gate_failed")
            batch.assert_not_called()
    def test_sportmonks_source_specific_aliases(self):
        from current_season_xg_preflight import sportmonks_identity
        from recent_two_season_xg import canonical
        for code,source,reference in (
            ("es.1","Deportivo A Coruna","Deportivo La Coruna"),
            ("es.1","Atletico de Madrid","Atletico Madrid"),
            ("es.1","Celta de Vigo","Celta Vigo"),
            ("fr.1","Olympique Marseille","Marseille"),
            ("fr.1","LOSC Lille","Lille"),
        ):
            self.assertEqual(sportmonks_identity(code,source),canonical(code,reference))
        self.assertEqual(sportmonks_identity("fr.1","Paris"),canonical("fr.1","Paris"))
    def test_extended_planning_window_and_fixture_date_freshness(self):
        now=datetime(2026,12,1,12,tzinfo=TR)
        rows={(date(2026,11,8)+timedelta(days=i*3),"arsenal","chelsea"):(i+1,1,0,(1.,.5)) for i in range(5)}
        reference=[dict(date=k[0].isoformat(),home=k[1],away=k[2],score=[1,0]) for k in rows]
        requested=[]
        def batches(code,day,now,reader):
            requested.append(day)
            offset=(day-now.date()).days
            if offset not in (1,8,14):return [],None
            return [dict(eventId=str(offset),date=day.isoformat(),home="arsenal",away="chelsea")],None
        with patch("current_season_xg_preflight.parse",return_value=(rows,{})),patch("current_season_xg_preflight.fetch_season",return_value=(reference,{"error":None})),patch("current_season_xg_preflight.fixture_batch",side_effect=batches):
            report=audit("en.1",2026,now,lambda _:b"x")
        self.assertEqual(len(requested),14)
        self.assertEqual(report["eligibleFixtures"],1)
        self.assertEqual(report["planningEligibleFixtures"],2)
        self.assertEqual(report["exclusions"]["stale_team_xg_history"],1)
        self.assertTrue(report["planningRequiresKickoffRecheck"])
    def test_planning_pool_does_not_double_count_providers(self):
        now=datetime(2026,12,1,12,tzinfo=TR)
        def fake(code,year,now,reader,alternate=False,sportmonks=False):
            ready=code in ("en.1","nl.1") and (alternate or sportmonks)
            return dict(league=code,status="coverage_passed" if ready else "source_error",
                        eligibleFixtures=(2 if sportmonks else 1) if ready else 0,
                        planningEligibleFixtures=(8 if sportmonks else 4) if ready else 0)
        with patch("current_season_xg_preflight.audit",side_effect=fake):
            report=build(now,lambda _:b"x")
        self.assertEqual(len(report["uniqueLeaguePlanningCohorts"]),9)
        self.assertEqual(report["planningEligibleFixtures"],12)
        self.assertEqual(report["nearEligibleFixtures"],3)
        self.assertEqual(report["forecastsRecorded"],0)
        self.assertFalse(report["productionModelValidated"])
    def test_failure_no_forecasts(self):
        def fail(_):raise OSError("unavailable")
        report=build(datetime(2026,12,1,12,tzinfo=TR),fail)
        self.assertEqual(report["coveragePassed"],0)
        self.assertEqual(report["forecastsRecorded"],0)
        self.assertFalse(report["productionModelValidated"])
if __name__=="__main__":unittest.main()

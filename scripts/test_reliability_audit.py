import copy
import unittest
from datetime import datetime,timezone
from reliability_audit import audit,MARKETS

STAMP="2026-11-29T10:00:00+00:00"
NOW=datetime(2026,11,29,11,tzinfo=timezone.utc)
def fixture():
    row=dict(date="2026-11-28",league="İngiltere Premier Lig",match="A – B")
    future=dict(row,date="2026-11-30")
    probabilities=dict(zip(MARKETS,[80,40,60]))
    market={}
    for key,brier,actual,correct in zip(MARKETS,[.04,.16,.16],[100,0,100],[1,1,1]):
        market[key]=dict(tested=1,brier=brier,actualRate=actual,classification=dict(threshold=.5,model="archived_daily",descriptiveOnly=True,tested=1,correct=correct,incorrect=1-correct))
    d=dict(daily=dict(updatedAt=STAMP,upcoming=[future],upcomingCount=1,candidateCount=1,candidates=[dict(future,markets=probabilities,expectedGoals={"home":1.2,"away":1.0})]),
        model_research=dict(updatedAt=STAMP,sourceUpdatedAt=STAMP,rows=[future],rejected=0,modelCalibrated=False),
        prediction_archive={"x":dict(row,recordedAt="2026-11-27T10:00:00Z",result=[1,1],markets=probabilities)},
        performance=dict(updatedAt=STAMP,errors=[],overall=dict(recorded=1,settled=1,pending=0,markets=market)),
        prospective_validation=dict(updatedAt=STAMP,errors=[],tested=1,minimumMatches=500,liveEnabled=False),
        unified_decision=dict(updatedAt=STAMP,testedMatches=1,decision="PAS",realBettingEnabled=False,selections=[]),
        score_provenance=dict(updatedAt=STAMP,crossArchiveConflicts=[],feedDisagreements=0,counts={"prospective":{},"performance":{"currently_corroborated":1}},rows=[dict(archive="performance",league="en.1",date=row["date"],home="A",away="B",result=[1,1],status="currently_corroborated")]),
        odds_continuity=dict(mode="fallback",archiveUsedForCurrentOdds=False))
    d["snapshot_integrity"]=dict(status="PASS",errors=[],reportTimestamps={k+".json":v["updatedAt"] for k,v in d.items() if "updatedAt" in v})
    return d

class ReliabilityTests(unittest.TestCase):
    def test_valid_research_warns_without_approval(self):
        report=audit(fixture(),NOW)
        self.assertEqual(report["status"],"WARN",report)
        self.assertEqual(report["metrics"]["missing_models"],0)
    def test_wrong_accuracy_and_stale_odds_fail(self):
        d=fixture()
        d["performance"]["overall"]["markets"]["1.5 Üst"]["classification"]["correct"]=0
        d["odds_continuity"]["archiveUsedForCurrentOdds"]=True
        self.assertEqual(audit(d,NOW)["status"],"FAIL")
        self.assertIn("classification_recompute:1.5 Üst",audit(d,NOW)["errors"])
    def test_duplicates_future_and_lock(self):
        d=fixture()
        d["daily"]["upcoming"].append(copy.deepcopy(d["daily"]["upcoming"][0]))
        d["unified_decision"]["realBettingEnabled"]=True
        self.assertIn("duplicate_or_missing_fixtures",audit(d,NOW)["errors"])
        self.assertIn("research_lock",audit(d,NOW)["errors"])
    def test_missing_models_warning_but_bad_identity_fails(self):
        d=fixture()
        d["daily"]["upcoming"].append(dict(date="2026-11-30",league="test",match="C – D"))
        d["daily"]["upcomingCount"]=2
        self.assertIn("incomplete_model_coverage",audit(d,NOW)["warnings"])
        d["model_research"]["rows"]=[]
        self.assertIn("model_coverage_identity",audit(d,NOW)["errors"])
    def test_stale_publication(self):
        d=fixture()
        now=datetime(2026,11,30,11,tzinfo=timezone.utc)
        self.assertIn("stale_report:daily",audit(d,now,check_age=True)["errors"])
    def test_provenance_conflict_and_identity(self):
        d=fixture()
        d["score_provenance"]["rows"][0]["status"]="source_conflict"
        d["score_provenance"]["counts"]["performance"]={"source_conflict":1}
        self.assertIn("unresolved_provenance_conflict",audit(d,NOW)["errors"])
        d["score_provenance"]["rows"][0]["result"]=[9,0]
        self.assertIn("performance_provenance_identity",audit(d,NOW)["errors"])
    def test_missing_provenance_rows(self):
        d=fixture()
        d["score_provenance"]["rows"]=[]
        self.assertIn("performance_provenance_identity",audit(d,NOW)["errors"])
    def test_late_archive(self):
        d=fixture()
        d["prediction_archive"]["x"]["recordedAt"]="2026-11-28T00:00:00Z"
        self.assertIn("late_archived_forecast",audit(d,NOW)["errors"])
if __name__=="__main__":unittest.main()

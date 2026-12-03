import json
import runpy
import shutil
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
from io import BytesIO

class TrackingTest(unittest.TestCase):
    def test_archive_and_settlement(self):
        today = datetime.now(timezone(timedelta(hours=3))).date()
        past = (today-timedelta(days=1)).isoformat()
        future = (today+timedelta(days=1)).isoformat()
        league = "İngiltere Championship"
        probs = {"1.5 Üst":80,"2.5 Üst":60,"KG Var":50}
        def candidate(d):
            return {"date":d,"league":league,"match":"A – B","markets":dict(probs)}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"scripts").mkdir()
            script=root/"scripts"/"track_performance.py"
            shutil.copyfile(Path(__file__).with_name("track_performance.py"),script)
            old=dict(candidate(past),result=None,recordedAt=(today-timedelta(days=2)).isoformat()+"T12:00:00+03:00")
            k=json.dumps([past,league,"A – B"],ensure_ascii=False)
            archive=root/"prediction_archive.json"
            archive.write_text(json.dumps({k:old}),encoding="utf-8")
            daily=root/"daily.json"
            stamp=datetime.now(timezone(timedelta(hours=3)))-timedelta(seconds=1)
            timing=dict(forecastTimingVersion="6.82",updatedAt=stamp.isoformat(),generationCompletedAt=stamp.isoformat(),historyCutoffExclusive=today.isoformat())
            # The synthetic input uses the same date cutoff as the actual job.
            future_candidate=dict(candidate(future),historyThrough=past,expectedGoals={"home":1.65,"away":2.11})
            daily.write_text(json.dumps(dict(timing,version="test",candidates=[future_candidate,candidate(today.isoformat())])),encoding="utf-8")
            (root/"fixture_coverage_audit.json").write_text(json.dumps(dict(version="4.92",mode="research_only",source="ESPN",archivesModified=False,dailyUpdatedAt=stamp.isoformat(),updatedAt=stamp.isoformat(),dates=[future],rows=[dict(league="en.2",status="same_date",espn=[dict(date=future,kickoff=future+"T18:00:00+03:00",match="A – B",eventId="123")])])),encoding="utf-8")
            payload=json.dumps([{"date":past,"team1":"C","team2":"D","score":[1,0]},{"date":past,"team1":"A","team2":"B","score":{"ft":[2,1]}}]).encode()
            with patch("urllib.request.urlopen",side_effect=lambda *a,**kw:BytesIO(payload)):
                runpy.run_path(str(script))
                report=json.loads((root/"performance.json").read_text())
                self.assertEqual(report["errors"],[])
                self.assertEqual(report["overall"]["recorded"],2)
                self.assertEqual(report["overall"]["settled"],0)
                self.assertEqual(report["overall"]["pending"],2)
                self.assertEqual(report["pendingDateStatus"],{"past":1,"today":0,"future":1,"invalidDate":0})
                self.assertEqual(report["pendingDateStatusAsOf"],today.isoformat())
                self.assertEqual(report["pendingEvidence"]["counts"],{"missingOrAmbiguousEvidence":1})
                self.assertFalse(report["pendingEvidence"]["settlementRulesChanged"])
                self.assertEqual(report["pendingEvidence"]["details"],[dict(date=past,league=league,match="A – B",reason="missingOrAmbiguousEvidence",fixtureEvidencePresent=False)])
                self.assertIsNone(report["lastVerifiedSettlementAt"])
                self.assertIsNone(json.loads(archive.read_text())[k]["result"])
                initial=json.loads(archive.read_text())
                self.assertNotIn("forecastTiming",initial[k])
                new=next(r for r in initial.values() if r["date"]==future)
                self.assertNotIn("scoreForecast",initial[k])
                self.assertEqual(new["fixtureEvidence"]["eventId"],"123")
                self.assertEqual(new["scoreForecast"]["topScores"][0]["score"],[1,2])
                self.assertEqual(report["exactScoreResearch"]["recorded"],1)
                self.assertEqual(report["exactScoreResearch"]["settled"],0)
                self.assertIsNone(report["exactScoreResearch"]["top1Rate"])
                if stamp.date()==today:
                    self.assertEqual(new["forecastTiming"]["historyCutoffExclusive"],today.isoformat())
                    self.assertEqual(new["forecastTiming"]["historyThrough"],past)
                    self.assertFalse(new["forecastTiming"]["sameSourceDataEstablished"])
                (root/"verified_results.json").write_text(json.dumps({"records":[{"date":past,"league":"en.2","home":"A","away":"B","result":[2,1],"sources":["https://example.org/a","https://example.net/b"]}]}),encoding="utf-8")
                runpy.run_path(str(script))
                report=json.loads((root/"performance.json").read_text())
                self.assertEqual(report["overall"]["settled"],1)
                self.assertEqual(report["periods"]["365"]["settled"],1)
                teams=report["teamVenueResearch"]["teams"]
                self.assertEqual(sum(x["home"]["settled"] for x in teams),1)
                self.assertEqual(sum(x["away"]["settled"] for x in teams),1)
                self.assertEqual(sum(x["home"]["recorded"] for x in teams),2)
                self.assertEqual(sum(x["away"]["recorded"] for x in teams),2)
                self.assertEqual(report["periods"]["365"]["markets"],report["periods"]["90"]["markets"])
                self.assertEqual(report["overall"]["pending"],1)
                self.assertEqual(report["pendingDateStatus"],{"past":0,"today":0,"future":1,"invalidDate":0})
                self.assertEqual(report["pendingEvidence"]["counts"],{})
                self.assertEqual(report["pendingEvidence"]["details"],[])
                self.assertEqual(report["lastVerifiedSettlementAt"],json.loads(archive.read_text())[k]["settledAt"])
                for market,expected in zip(probs,[0.04,0.16,0.25]):
                    self.assertAlmostEqual(report["overall"]["markets"][market]["brier"],expected)
                for market in probs:
                    self.assertEqual(report["overall"]["markets"][market]["classification"],dict(threshold=0.5,model="archived_daily",descriptiveOnly=True,tested=1,correct=1,incorrect=0))
                changed=dict(candidate(future),expectedGoals={"home":9,"away":9})
                changed["markets"]["1.5 Üst"]=10
                daily.write_text(json.dumps({"candidates":[changed]}))
                runpy.run_path(str(script))
                records=json.loads(archive.read_text())
                self.assertEqual(len(records),2)
                self.assertEqual(next(r for r in records.values() if r["date"]==future)["scoreForecast"],new["scoreForecast"])
                self.assertEqual(records[k]["result"],[2,1])
                self.assertEqual(next(r for r in records.values() if r["date"]==future)["markets"]["1.5 Üst"],80)
                self.assertEqual(next(r for r in records.values() if r["date"]==future).get("forecastTiming"),new.get("forecastTiming"))

if __name__=="__main__":
    unittest.main()

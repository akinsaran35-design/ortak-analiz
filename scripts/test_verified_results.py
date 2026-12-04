import copy
import json
import tempfile
from pathlib import Path
import unittest
from datetime import datetime, timezone, timedelta
from verified_results import settle_verified,load_verified

class VerifiedResultsTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,11,26,17,tzinfo=timezone(timedelta(hours=3)))
        self.record={"date":"2026-11-25","league":"en.2","home":"A","away":"B","recordedAt":"2026-11-24T18:00:00+03:00","candidate":.7,"result":None}
        self.result={"date":"2026-11-25","league":"en.2","home":"A","away":"B","result":[2,1],"sources":["https://example.org/a","https://example.net/b"]}
    def test_preserve_prediction(self):
        archive={"key":copy.deepcopy(self.record)}
        self.assertEqual(settle_verified(archive,[self.result],self.now),1)
        self.assertEqual(archive["key"]["candidate"],.7)
        self.assertEqual(archive["key"]["recordedAt"],self.record["recordedAt"])
        self.assertEqual(archive["key"]["result"],[2,1])
        self.assertEqual(settle_verified(archive,[self.result],self.now),0)
    def test_reject_conflict_wrong_date_single_source_late(self):
        for rows in ([self.result,dict(self.result,result=[0,0])],[dict(self.result,date="2026-11-24")],[dict(self.result,sources=["https://example.org/a"])],[dict(self.result,result=[True,1])]):
            archive={"key":copy.deepcopy(self.record)}
            self.assertEqual(settle_verified(archive,rows,self.now),0)
            self.assertIsNone(archive["key"]["result"])
        late={"key":dict(self.record,recordedAt="2026-11-25T10:00:00+03:00")}
        self.assertEqual(settle_verified(late,[self.result],self.now),0)
    def test_tracking_schema(self):
        archive={"key":dict(self.record,league="Championship",match="A – B")}
        self.assertEqual(settle_verified(archive,[self.result],self.now,{"Championship":"en.2"}),1)

    def test_distinct_hosts_and_conflict_veto(self):
        from multi_league_results import source_urls
        archive={"key":copy.deepcopy(self.record)}
        self.assertEqual(settle_verified(archive,[dict(self.result,sources=["https://example.org/a","https://example.org/b"])],self.now),0)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/"verified_results.json").write_text(json.dumps({"records":[self.result]}))
            day=self.result["date"]
            feed={"version":"4.69","updatedAt":self.now.isoformat(),"groups":[{"league":"en.2","date":day,"sources":list(source_urls("en.2",day)),"errors":[],"rows":[{"date":day,"home":"A","away":"B","status":"conflict","csv":[2,1],"espn":[1,1]}]}]}
            (p/"multi_league_results.json").write_text(json.dumps(feed))
            self.assertEqual(load_verified(p,self.now),[])
            self.assertEqual(settle_verified(archive,load_verified(p,self.now),self.now),0)
            self.assertIsNone(archive["key"]["result"])
            feed["version"]="4.70"
            feed["groups"][0]["errors"]=["csv:OSError"]
            (p/"multi_league_results.json").write_text(json.dumps(feed))
            self.assertEqual(load_verified(p,self.now),[])

    def test_same_day_requires_fresh_final_and_pre_match_evidence(self):
        from multi_league_results import source_urls
        day=self.now.date().isoformat()
        evidence=dict(source="ESPN",eventId="123",kickoff=day+"T12:00:00+03:00",observedAt="2026-11-25T10:00:00+03:00")
        original=dict(self.record,date=day,recordedAt="2026-11-25T18:00:00+03:00",fixtureEvidence=evidence)
        result=dict(self.result,date=day,sources=list(source_urls("en.2",day)),sameDayFinalObservedAt=self.now.isoformat())
        for r in (dict(result,sameDayFinalObservedAt="2026-11-26T15:00:00+03:00"),dict(result,sources=["https://example.org/a","https://example.net/b"]),{k:v for k,v in result.items() if k!="sameDayFinalObservedAt"}):
            self.assertEqual(settle_verified({"key":copy.deepcopy(original)},[r],self.now,allow_today=True),0)
        self.assertEqual(settle_verified({"key":copy.deepcopy(original)},[result],self.now),0)
        self.assertEqual(settle_verified({"key":dict(original,fixtureEvidence=dict(evidence,kickoff=day+"T16:00:00+03:00"))},[result],self.now,allow_today=True),0)
        archive={"key":copy.deepcopy(original)}
        self.assertEqual(settle_verified(archive,[result],self.now,allow_today=True),1)
        self.assertEqual(archive["key"]["result"],[2,1])
        self.assertEqual(settle_verified(archive,[result],self.now,allow_today=True),0)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/"verified_results.json").write_text(json.dumps({"records":[result]}))
            self.assertNotIn("sameDayFinalObservedAt",load_verified(p,self.now,include_today=True)[0])

if __name__=="__main__": unittest.main()

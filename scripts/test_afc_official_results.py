import unittest
from datetime import datetime,timezone,timedelta
from afc_official_results import sections,find_result,audit,URL
TR=timezone(timedelta(hours=3))
NOW=datetime(2026,12,1,18,30,tzinfo=TR)
R=dict(league="afc.champions",home="Beijing Guoan",away="Ratchaburi FC",kickoff="2026-12-01T12:15:00+00:00",score=[0,1])
HTML=b"<h2>Tue, 1 Dec 2026 (JST)</h2><div>League Stage Matchday 6 - East</div><div>21:15 KO <b>Beijing FC</b><small>BeijingFC</small><span>2</span> Full Time <span>1</span><b>Ratchaburi FC</b><small>Ratchaburi</small></div><h2>Wed, 2 Dec 2026 (JST)</h2>"
class Tests(unittest.TestCase):
    def test_explicit_final(self):
        self.assertEqual(find_result(sections(HTML),R),{"status":"official_source_final","observedScore":[2,1]})
    def test_live_and_date_and_phase(self):
        for raw in (HTML.replace(b"Full Time",b"Second Half"),HTML.replace(b"21:15 KO",b"19:00 KO"),HTML.replace(b"League Stage Matchday",b"Quarter Final"),HTML.replace(b"1 Dec 2026",b"3 Dec 2026")):
            self.assertNotEqual(find_result(sections(raw),R)["status"],"official_source_final")
    def test_conflicts(self):
        self.assertEqual(find_result(sections(HTML.replace(b"<span>1</span>",b"<span>0</span>")),R)["status"],"score_conflict")
        self.assertEqual(find_result(sections(HTML),dict(R,home="Ratchaburi FC",away="Beijing Guoan"))["status"],"no_explicit_final")
    def test_audit_only(self):
        cov={"observations":{"x":{"status":"single_source_final","observedScore":[2,1]}}}
        result=audit({"x":R},cov,NOW,lambda url:HTML if url==URL else b"")
        self.assertEqual(result["rows"]["x"]["comparison"],"agree")
        self.assertFalse(result["rows"]["x"]["usedForSettlement"])
        cov["observations"]["x"]["observedScore"]=[3,1]
        self.assertEqual(audit({"x":R},cov,NOW,lambda _:HTML)["rows"]["x"]["comparison"],"conflict")
        self.assertEqual(audit({"x":R},cov,NOW-timedelta(hours=2),lambda _:self.fail("early request"))["status"],"no_due_afc_records")
if __name__=="__main__":unittest.main()

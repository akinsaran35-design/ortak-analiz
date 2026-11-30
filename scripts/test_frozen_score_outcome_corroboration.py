import json,unittest
from frozen_score_outcome_corroboration import audit,identity,HISTORICAL_ALIASES
class AuditTests(unittest.TestCase):
    def test_reviewed_historical_aliases(self):
        day="2023-09-01"
        self.assertEqual(sum(len(v) for v in HISTORICAL_ALIASES.values()),18)
        for code,aliases in HISTORICAL_ALIASES.items():
            for short,full in aliases.items():
                self.assertEqual(identity(code,day,short,"opponent"),identity(code,day,full,"opponent"))
                self.assertNotEqual(identity("sco.1",day,short,"opponent"),identity("sco.1",day,full,"opponent"))
                self.assertNotEqual(identity(code,day,short,"opponent"),identity(code,day,"opponent",full))
        self.assertNotEqual(identity("fra.2",day,"ajaccio","bastia"),identity("fra.2","2023-09-02","ac ajaccio","bastia"))
    def test_exact_score_identity_and_ambiguity(self):
        day="2026-11-20"
        def row(h,a,s):return dict(league="sco.1",date=day,home=h,away=a,observedScore=s)
        def event(h,a,s):
            stamp=day+"T12:00:00Z"
            return dict(date=stamp,competitions=[dict(date=stamp,
                status=dict(type=dict(completed=True,name="STATUS_FULL_TIME")),
                competitors=[dict(homeAway=side,team=dict(displayName=team),score=str(n))
                             for side,team,n in zip(("home","away"),(h,a),s)])])
        rows=[row("hearts","celtic",[1,0]),row("a","b",[2,0]),row("c","d",[1,0]),row("e","f",[0,0])]
        payload=dict(events=[event("Heart of Midlothian","Celtic",[1,0]),event("A","B",[1,0]),
                             event("C","D",[1,0]),event("C","D",[1,0])])
        unresolved=[]
        matched,report=audit(rows,lambda url:json.dumps(payload).encode(),unresolved=unresolved)
        self.assertEqual(unresolved,rows[3:])
        self.assertEqual(matched,rows[:1])
        self.assertEqual(report["counts"],dict(corroborated=1,conflict=1,ambiguous=1,unmatched=1))
        self.assertEqual(report["requested"],1)
        self.assertEqual(report["identityDiagnostics"]["sco.1"]["conflictExamples"],
                         [dict(date=day,home="a",away="b",csvScore=[2,0],espnScore=[1,0])])
        self.assertEqual(report["identityDiagnostics"]["sco.1"]["conflictExamplesOmitted"],0)
        d=report["identityDiagnostics"]["sco.1"]
        self.assertEqual(d["unknownPrimaryTeams"],{"e":1,"f":1})
        self.assertEqual(d["unmatchedWithBothTeamsKnown"],0)
        self.assertEqual(d["unmatchedExamples"][0]["unknownReferenceTeams"],["e","f"])
        self.assertTrue(d["unmatchedExamples"][0]["referenceDateHasCompletedScores"])
    def test_source_error(self):
        row=dict(league="sco.1",date="2026-11-20",home="a",away="b",observedScore=[0,0])
        def fail(url):raise OSError("unavailable")
        matched,r=audit([row],fail)
        self.assertEqual(matched,[])
        self.assertEqual(r["counts"],{"sourceError":1})
        self.assertEqual(r["requestErrors"],1)
        self.assertEqual(r["identityDiagnostics"]["sco.1"]["unknownPrimaryTeams"],{})
if __name__=="__main__":unittest.main()

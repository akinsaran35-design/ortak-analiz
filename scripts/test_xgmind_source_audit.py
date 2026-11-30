import unittest,json
from datetime import date
from xgmind_source_audit import result_key,SPORTS,audit,crosscheck,fallback_scores,diagnose_unmatched
HEADER="match_id,match_date,league,home_team,away_team,home_score,away_score,xg_home,xg_away,data_provider\n"
class AuditTests(unittest.TestCase):
    def test_reviewed_aliases_are_scoped_and_scores_still_required(self):
        for code,a,b in (("de.1","1. FC Heidenheim","Heidenheim"),
                         ("de.1","1899 Hoffenheim","TSG Hoffenheim"),
                         ("de.1","VfL Wolfsburg","Wolfsburg"),
                         ("en.2","Hull City","Hull"),
                         ("en.2","Oxford United","Oxford"),
                         ("en.2","Sheffield Wednesday","Sheffield Weds"),
                         ("fr.1","ESTAC Troyes","Troyes")):
            self.assertEqual(result_key(a,code,SPORTS[code]),result_key(b,code,SPORTS[code]))
        self.assertNotEqual(result_key("Sheffield Wednesday","en.1",SPORTS["en.1"]),
                            result_key("Sheffield Weds","en.1",SPORTS["en.1"]))
        self.assertNotEqual(result_key("Sheffield Wednesday","en.2",SPORTS["en.2"]),
                            result_key("Sheffield United","en.2",SPORTS["en.2"]))
        raw=(HEADER+"1,2026-11-01,Bundesliga,1899 Hoffenheim,VfL Wolfsburg,2,1,1,1,x").encode()
        history=[dict(league="de.1",date="2026-11-01",home="TSG Hoffenheim",away="Wolfsburg",score=[0,1])]
        r=crosscheck(raw,history,date(2026,11,30))
        self.assertEqual(r["scoreConflict"],1)
        self.assertEqual(r["scoreAgreed"],0)
        self.assertEqual(r["independentlyVerifiedXg"],0)
    def test_pairs_and_rejections(self):
        rows=["1,2026-11-01,Premier League,A,B,2,1,1.5,0.8,x",
              "2,2026-11-02,Premier League,B,A,0,0,,0,x",
              "3,2026-11-03,Premier League,A,C,1,0,nan,0,x",
              "4,2026-12-01,Premier League,C,A,1,0,1,0,x",
              "5,2026-11-04,Premier League,A,D,1,0,1,0,x",
              "6,2026-11-04,Premier League,A,D,1,0,1,0,x"]
        r=audit((HEADER+"\n".join(rows)).encode(),date(2026,11,30))
        self.assertEqual(r["validFixtures"],3)
        self.assertEqual(r["reportedXgPairs"],1)
        self.assertEqual(r["rejected"],{"invalid_fixture":1,"duplicate_identity":2})
        self.assertEqual(r["leagues"]["Premier League"]["missingXgPair"],1)
        self.assertEqual(r["leagues"]["Premier League"]["invalidXgPair"],1)
        self.assertFalse(r["usedForTraining"])
        self.assertEqual(r["independentlyVerifiedXg"],0)
    def test_zero_is_valid(self):
        r=audit((HEADER+"1,2026-11-01,Premier League,A,B,0,0,0,0,x").encode(),date(2026,11,30))
        self.assertEqual(r["reportedXgPairs"],1)
    def test_bad_schema(self):
        with self.assertRaises(ValueError):audit(b"a,b\n1,2",date(2026,11,30))
    def test_score_agreement_not_xg_verification(self):
        rows=["1,2026-11-01,Premier League,Arsenal,Chelsea,2,1,1.5,0.8,x",
              "2,2026-11-02,Premier League,Chelsea,Arsenal,0,0,1,0,x",
              "3,2026-11-03,Premier League,Arsenal,Chelsea,1,0,1,0,x"]
        history=[dict(league="en.1",date="2026-11-01",home="Arsenal",away="Chelsea",score=[2,1]),
                 dict(league="en.1",date="2026-11-02",home="Chelsea",away="Arsenal",score=[1,0])]
        r=crosscheck((HEADER+"\n".join(rows)).encode(),history,date(2026,11,30))
        self.assertEqual(r["scoreAgreed"],1)
        self.assertEqual(r["scoreConflict"],1)
        self.assertEqual(r["unmatched"],1)
        self.assertEqual(r["xgRowsWithScoreAgreement"],1)
        self.assertEqual(r["independentlyVerifiedXg"],0)
        self.assertFalse(r["usedForTraining"])
    def test_fallback_only_exact_unmatched(self):
        rows=["1,2026-11-01,Premier League,Arsenal,Chelsea,2,1,1.5,0.8,x",
              "2,2026-11-02,Premier League,Chelsea,Arsenal,0,0,1,0,x",
              "3,2026-11-03,Premier League,Arsenal,Chelsea,1,0,nan,0,x"]
        history=[dict(league="en.1",date="2026-11-02",home="Chelsea",away="Arsenal",score=[1,0])]
        unmatched=[]
        r=crosscheck((HEADER+"\n".join(rows)).encode(),history,date(2026,11,30),unmatched)
        self.assertEqual(r["unmatched"],2)
        self.assertEqual(r["scoreConflict"],1)
        def reader(url):
            day="2026-11-03" if "20261103" in url else "2026-11-01"
            event=dict(date=day+"T12:00:00Z",competitions=[dict(
                date=day+"T12:00:00Z",status=dict(type=dict(completed=True,name="STATUS_FULL_TIME")),
                competitors=[dict(homeAway="home",team=dict(displayName="Arsenal"),score="1"),
                             dict(homeAway="away",team=dict(displayName="Chelsea"),score="0")])])
            self.assertIn("/eng.1/scoreboard",url)
            return json.dumps(dict(events=[event])).encode()
        remaining=[]
        result=fallback_scores(unmatched,reader,remaining=remaining)
        self.assertEqual(remaining,[])
        self.assertEqual(result["scoreAgreed"],1)
        self.assertEqual(result["scoreConflict"],1)
        self.assertEqual(result["xgRowsWithScoreAgreement"],0)
        self.assertEqual(result["independentlyVerifiedXg"],0)
        limited=fallback_scores(unmatched,reader,limit=1)
        self.assertEqual(limited["notChecked"],1)
        self.assertEqual(limited["checked"],1)
    def test_diagnostics_do_not_approve_shifted_matches(self):
        code="en.1"
        history=[dict(league=code,date="2026-11-02",home="Arsenal",away="Chelsea",score=[2,1])]
        missing=[((code,"2026-11-01","arsenal","chelsea"),[2,1],True),
                 ((code,"2026-11-01","arsenal","unknown"),[0,0],True)]
        r=diagnose_unmatched(missing,history)
        self.assertEqual(r["unresolved"],2)
        self.assertEqual(r["leagues"][code]["nearbyScoreAgreesDiagnosticOnly"],1)
        self.assertEqual(r["leagues"][code]["teamNameNotInReference"],1)
        self.assertEqual(r["automaticMatchesAdded"],0)
        self.assertEqual(r["unknownTeamNames"][code],{"unknown":1})
        self.assertEqual(r["referenceTeamNames"][code],["arsenal","chelsea"])
        self.assertTrue(r["identityEvidenceOnly"])
        self.assertEqual(len(r["residualFixtures"]),2)
        self.assertEqual(r["residualFixtures"][1]["missingReferenceTeams"],["unknown"])
        self.assertFalse(r["residualFixtures"][0]["referenceDatePresent"])
        self.assertEqual(r["residualFixturesOmitted"],0)
        self.assertFalse(r["usedForTraining"])
if __name__=="__main__":unittest.main()

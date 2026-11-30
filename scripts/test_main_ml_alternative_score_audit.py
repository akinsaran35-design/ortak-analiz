import unittest,json,copy
from datetime import datetime
from results_source_pilot import TR
from main_ml_alternative_score_audit import audit
class AuditTests(unittest.TestCase):
    def test_agreement_and_conflict_do_not_settle(self):
        f=dict(league="en.1",date="2026-11-29",home="arsenal",away="chelsea",eventId="123",
               recordedAt="2026-11-28T10:00:00+03:00",kickoff="2026-11-29T15:00:00+03:00")
        ledger=dict(forecasts={"a":f},settlements={},quarantine={})
        old=copy.deepcopy(ledger)
        event=dict(id="123",date="2026-11-29T12:00:00Z",competitions=[dict(
            date="2026-11-29T12:00:00Z",status=dict(type=dict(completed=True,name="STATUS_FULL_TIME")),
            competitors=[dict(homeAway="home",team=dict(displayName="Arsenal"),score="2"),
                         dict(homeAway="away",team=dict(displayName="Chelsea"),score="1")])])
        fixture=dict(date="2026-11-29",team1="Arsenal",team2="Chelsea",score=dict(ft=[2,1]))
        def reader(url):
            if "football-data" in url:return b"Date,HomeTeam,AwayTeam,FTHG,FTAG\n"
            if "espn" in url:return json.dumps(dict(events=[event])).encode()
            return json.dumps(dict(matches=[fixture])).encode()
        now=datetime(2026,11,30,12,tzinfo=TR)
        self.assertEqual(audit(ledger,now,reader)["counts"],{"alternative_score_agreement":1})
        fixture["score"]["ft"]=[1,1]
        self.assertEqual(audit(ledger,now,reader)["counts"],{"alternative_score_conflict":1})
        self.assertEqual(ledger,old)
    def test_turkey_original_sources_are_not_excluded(self):
        from main_leagues_ml_preflight import identity
        f=dict(league="tr.1",date="2026-11-29",home=identity("tr.1","Galatasaray"),away=identity("tr.1","Fenerbahce"),eventId="123",
               recordedAt="2026-11-28T10:00:00+03:00",kickoff="2026-11-29T15:00:00+03:00")
        ledger=dict(forecasts={"a":f},settlements={},quarantine={})
        event=dict(id="123",date="2026-11-29T12:00:00Z",competitions=[dict(date="2026-11-29T12:00:00Z",
            status=dict(type=dict(completed=True,name="STATUS_FULL_TIME")),
            competitors=[dict(homeAway="home",team=dict(displayName="Galatasaray"),score="2"),
                         dict(homeAway="away",team=dict(displayName="Fenerbahce"),score="1")])])
        def reader(url):
            if "football-data" in url:return b"Date,HomeTeam,AwayTeam,FTHG,FTAG\n29/11/2026,Galatasaray,Fenerbahce,2,1\n"
            if "espn" in url:return json.dumps(dict(events=[event])).encode()
            raise AssertionError("unapproved alternative must not be queried")
        self.assertEqual(audit(ledger,datetime(2026,11,30,12,tzinfo=TR),reader)["counts"],{"original_sources_agree":1})
if __name__=="__main__":unittest.main()

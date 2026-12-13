import csv
import io
import unittest
from licensed_sample_event_audit import audit, corroborate, reference_scores

FIELDS=["event_id","league","kickoff_utc","home_team","away_team","home_score","away_score","home_score_regulation","away_score_regulation","result"]
ROW=dict(zip(FIELDS,["1","Premier League","2026-01-01T12:00:00Z","A","B","2","1","2","1","home"]))
def payload(rows):
    f=io.StringIO()
    w=csv.DictWriter(f,fieldnames=FIELDS)
    w.writeheader()
    w.writerows(rows)
    return f.getvalue().encode()

class Tests(unittest.TestCase):
    def test_football_only(self):
        r=audit(payload([ROW,dict(ROW,event_id="2",league="NBA")]))
        self.assertEqual(r["premierLeagueEvents"],1)
        self.assertEqual(r["excludedOtherEvents"],1)
        self.assertFalse(r["oddsRead"])
        self.assertFalse(r["scoreIndependentlyVerified"])
    def test_publisher_league_label(self):
        r=audit(payload([dict(ROW,league="England Premier League"),dict(ROW,event_id="2",league="England Championship")]))
        self.assertEqual(r["premierLeagueEvents"],1)
        self.assertEqual(r["excludedOtherEvents"],1)
    def test_cache_reconciliation(self):
        rows=[dict(ROW,event_id=str(i+1),home_team=home,away_team="Chelsea",kickoff_utc=f"2026-01-0{i+1}T12:00:00Z") for i,home in enumerate(["Arsenal","Liverpool","Everton","Unknown"])]
        cache={"seasons":{"en.1|2025-26":{"rows":[
            {"date":"2026-01-01","team1":"Arsenal FC","team2":"Chelsea FC","score":{"ft":[2,1]}},
            {"date":"2026-01-02","team1":"Liverpool FC","team2":"Chelsea FC","score":{"ft":[1,0]}}
        ]}}}
        report=audit(payload(rows),cache)["cacheComparison"]
        self.assertEqual([report[k] for k in ("scoreAgreement","scoreConflict","notInCache","unresolvedTeamIdentity")],[1,1,1,1])
        self.assertFalse(report["cacheModified"])
    def test_reference_disputed_scores(self):
        day="2026-01-01"
        key=(day,"arsenal","chelsea")
        def payload_for(h,a):
            return {"events":[{"competitions":[{"date":day+"T15:00:00Z",
                "status":{"type":{"completed":True,"name":"STATUS_FULL_TIME"}},
                "competitors":[{"homeAway":"home","team":{"displayName":"Arsenal"},"score":str(h)},
                               {"homeAway":"away","team":{"displayName":"Chelsea"},"score":str(a)}]}]}]}
        for sample,old,actual,label in [
            ((2,1),(1,0),(2,1),"sampleSupportedConflict"),
            ((2,1),(1,0),(1,0),"cacheSupportedConflict"),
            ((2,1),(1,0),(0,0),"neitherSupportedConflict"),
            ((2,1),None,(2,1),"sampleSupportedMissing"),
            ((2,1),None,(1,0),"sampleContradictedMissing")]:
            report=corroborate([(key,sample,old)],lambda _:payload_for(*actual))
            self.assertEqual(report[label],1)
            self.assertFalse(report["automaticCorrections"])
        self.assertEqual(corroborate([(key,(2,1),None)],lambda _:{"events":[]})["unmatched"],1)
        self.assertEqual(reference_scores(payload_for(2,1),"2026-01-02"),{})
        def unavailable(_):
            raise OSError("unavailable")
        self.assertEqual(corroborate([(key,(2,1),None)],unavailable)["sourceError"],1)
    def test_stage_only_supported_unique_season_pairs(self):
        rows=[dict(ROW,event_id=str(i+1),home_team=h,away_team=a,kickoff_utc="2026-01-01T12:00:00Z") for i,(h,a) in enumerate([("Arsenal","Chelsea"),("Liverpool","Chelsea"),("Everton","Chelsea")])]
        cache={"seasons":{"en.1|2025-26":{"rows":[
            {"date":"2025-12-20","team1":"Arsenal FC","team2":"Chelsea FC","score":{"ft":[2,1]}},
            {"date":"2025-12-21","team1":"Liverpool FC","team2":"Arsenal FC","score":{"ft":[1,0]}},
            {"date":"2025-12-22","team1":"Everton FC","team2":"Arsenal FC","score":{"ft":[1,0]}}
        ]}}}
        def ref(day):
            return {"events":[{"competitions":[{"date":day+"T15:00:00Z","status":{"type":{"completed":True,"name":"STATUS_FULL_TIME"}},"competitors":[{"homeAway":"home","team":{"displayName":h},"score":str(v)},{"homeAway":"away","team":{"displayName":"Chelsea"},"score":"1"}]}]} for h,v in [("Arsenal",2),("Liverpool",2),("Everton",0)]]}
        staged=[]
        before=repr(cache)
        result=audit(payload(rows),cache,ref,staged)["cacheComparison"]
        self.assertEqual(result["thirdSourceCheck"]["sampleSupportedMissing"],2)
        self.assertEqual(result["staging"]["blockedPairOrName"],1)
        self.assertEqual(result["staging"]["eligible"],1)
        self.assertEqual(staged,[{"date":"2026-01-01","team1":"Liverpool FC","team2":"Chelsea FC","score":{"ft":[2,1]}}])
        self.assertEqual(repr(cache),before)
    def test_duplicate_event(self):
        with self.assertRaises(ValueError):
            audit(payload([ROW,ROW]))
    def test_duplicate_fixture(self):
        with self.assertRaises(ValueError):
            audit(payload([ROW,dict(ROW,event_id="2")]))
    def test_score_mismatch(self):
        with self.assertRaises(ValueError):
            audit(payload([dict(ROW,result="away")]))
    def test_timezone_required(self):
        with self.assertRaises(ValueError):
            audit(payload([dict(ROW,kickoff_utc="2026-01-01T12:00:00")]))
if __name__=="__main__":
    unittest.main()

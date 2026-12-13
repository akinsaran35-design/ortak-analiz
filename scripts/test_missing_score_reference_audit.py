import unittest
from datetime import date
from missing_score_reference_audit import compare,reference_index,key,probe,choose_days,reconcile_cache
from urllib.error import HTTPError

DAY="2026-01-01"
START=date(2025,7,1)
STOP=date(2026,7,1)
def row(h,a,ft=None):
    return {"date":DAY,"team1":h,"team2":a,"score":{} if ft is None else {"ft":ft}}
class Tests(unittest.TestCase):
    def test_missing_and_anchor_counts(self):
        rows=[row("Arsenal","Chelsea"),row("Liverpool","Everton",[1,0]),row("Fulham","Brentford"),row("Burnley","Sunderland")]
        ref={key("en.1",DAY,"Arsenal","Chelsea"):[(0,0)],key("en.1",DAY,"Liverpool","Everton"):[(1,0)],
             key("en.1",DAY,"Fulham","Brentford"):[(0,0),(0,0)]}
        r=compare(rows,ref,"en.1",START,STOP)
        self.assertEqual([r[x] for x in ("missingPrimary","missingReferenceFinal","missingReferenceGoalless","missingAmbiguous","missingUnmatched","anchorAgreement")],[3,1,1,1,1,1])
    def test_duplicate_primary_blocked(self):
        r=compare([row("Arsenal","Chelsea")]*2,{},"en.1",START,STOP)
        self.assertEqual(r["ambiguousPrimary"],2)
        self.assertNotIn("missingPrimary",r)
    def test_bounded_days_and_rate_stop(self):
        rows=[row("Arsenal","Chelsea"),row("Liverpool","Everton"),dict(row("Fulham","Brentford"),date="2026-01-02"),dict(row("Burnley","Sunderland"),date="2026-01-03")]
        days,total=choose_days(rows,START,STOP)
        self.assertEqual(total,4)
        self.assertEqual([d.isoformat() for d in days],["2026-01-01","2026-01-03"])
        calls=[]
        def reader(url):
            calls.append(url)
            if len(calls)==1:return {"matches":rows}
            raise HTTPError(url,429,"limited",{},None)
        result=probe("en.1","2025-26",reader,lambda _:None)
        self.assertEqual(len(calls),2)
        self.assertEqual(result["stopReason"],"reference_access_or_rate_limit")
        self.assertEqual(result["errors"][0]["httpStatus"],429)
        self.assertEqual(result["inventoryMissingScores"],4)
    def test_cache_reconciliation(self):
        old=[row("Arsenal","Chelsea",[0,0]),row("Liverpool","Everton",[1,0]),dict(row("Fulham","Brentford",[1,1]),date="2026-01-02"),row("Burnley","Sunderland",[0,0]),row("Burnley","Sunderland",[0,0])]
        candidates=[(key("en.1",DAY,h,a),score) for h,a,score in [
            ("Arsenal","Chelsea",(0,0)),("Liverpool","Everton",(2,0)),("Fulham","Brentford",(1,1)),
            ("Burnley","Sunderland",(0,0)),("Newcastle","Tottenham",(0,0))]]
        result=reconcile_cache(candidates,old,"en.1")
        self.assertEqual([result[k] for k in ("alreadyPresent","cacheConflict","samePairDifferentDate","cacheAmbiguous","newReferenceOnly","newGoalless")],[1,1,1,1,1,1])
        self.assertEqual(result["candidateCount"],5)
        self.assertFalse(result["cacheModified"])
    def test_reference_final_only(self):
        comp={"date":DAY+"T15:00:00Z","status":{"type":{"completed":True,"name":"STATUS_FULL_TIME"}},
            "competitors":[{"homeAway":"home","team":{"displayName":"Arsenal"},"score":"0"},{"homeAway":"away","team":{"displayName":"Chelsea"},"score":"0"}]}
        r=reference_index({"events":[{"competitions":[comp]}]},"en.1",START,STOP)
        self.assertEqual(list(r.values()),[[(0,0)]])
        comp["status"]["type"]["completed"]=False
        self.assertEqual(reference_index({"events":[{"competitions":[comp]}]},"en.1",START,STOP),{})
if __name__=="__main__":unittest.main()

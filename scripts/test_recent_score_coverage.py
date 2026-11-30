import unittest
from datetime import date,datetime
from urllib.error import HTTPError
from recent_score_coverage import compare,probe

class CoverageTests(unittest.TestCase):
    def test_agreement_missing_conflict_and_nonfinal(self):
        today=date(2026,11,30)
        def cached(d,h,a,s):return dict(date=d,team1=h,team2=a,score={"ft":s})
        def event(i,d,h,a,s,state="post",status="STATUS_FULL_TIME"):
            return dict(eventId=str(i),kickoff=d+"T18:00:00+03:00",home=h,away=a,score=s,state=state,status=status)
        cache={"seasons":{"en.1|2026-27":{"rows":[cached("2026-11-24","A","B",[1,0]),cached("2026-11-25","C","D",[0,0]),cached("2026-11-26","E","F",[2,1]),cached("2026-09-20","I","J",[1,0])]}}}
        observed=[event(1,"2026-11-24","A","B",[1,0]),event(2,"2026-11-25","C","D",[1,1]),event(3,"2026-11-27","G","H",[2,0]),event(4,"2026-11-28","K","L",[0,0],"in","STATUS_IN_PROGRESS"),event(5,"2026-11-30","M","N",[1,0])]
        report=compare(cache,"en.1","soccer_epl",today,observed)
        self.assertEqual(report["counts"],{"agreement":1,"conflict":1,"cache_only":1,"scoreboard_only":1})
    def test_conflicting_provider_ids_are_ambiguous(self):
        today=date(2026,11,30)
        row=dict(eventId="1",kickoff="2026-11-29T18:00:00+03:00",home="A",away="B",score=[1,0],state="post",status="STATUS_FULL_TIME")
        self.assertEqual(compare({},"en.1","soccer_epl",today,[row,dict(row,score=[2,0])])["counts"],{"ambiguous":1})
    def test_range_not_supported_fallback(self):
        now=datetime.fromisoformat("2026-11-30T07:00:00+03:00")
        calls=[]
        def reader(url):
            calls.append(url)
            if "&limit=" in url:raise HTTPError(url,400,"unsupported",None,None)
            return b'{"events":[]}'
        report=probe({},("Premier League","en.1","soccer_epl"),now,reader)
        self.assertEqual(report["method"],"daily_fallback")
        self.assertEqual(report["status"],"sampled")
        self.assertEqual(len(calls),8)
        self.assertEqual(len(report["sampledDays"]),7)
    def test_access_restriction_no_retry(self):
        now=datetime.fromisoformat("2026-11-30T07:00:00+03:00")
        for code in (401,403,429,503):
            calls=[]
            def reader(url):
                calls.append(url)
                raise HTTPError(url,code,"unavailable",None,None)
            report=probe({},("Premier League","en.1","soccer_epl"),now,reader)
            self.assertEqual(report["status"],"unavailable")
            self.assertEqual(report["httpStatus"],code)
            self.assertEqual(len(calls),1)
if __name__=="__main__":unittest.main()


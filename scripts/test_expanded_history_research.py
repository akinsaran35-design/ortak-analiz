import unittest
from datetime import date,timedelta
from expanded_history_research import parse,replay,market_report,collect,LEAGUES
class ExpandedHistoryTests(unittest.TestCase):
    def test_parse(self):
        raw=b"Date,HomeTeam,AwayTeam,FTHG,FTAG\n01/08/21,A,B,2,1\n01/08/21,A,B,1,1\n02/08/21,C,D,0,0\n02/08/21,C,D,0,0\n03/08/20,A,B,2,2\n"
        rows,invalid,conflicts=parse(raw,2021)
        self.assertEqual(rows,{(date(2021,8,2),"c","d"):(0,0)})
        self.assertEqual((invalid,conflicts),(1,1))
    def test_no_target_date_leakage(self):
        d=date(2021,8,1)
        rows={(d+timedelta(days=i),"a","b"):(2,1) for i in range(10)}
        target=d+timedelta(days=10)
        rows[(target,"a","b")]=(0,0)
        rows[(target,"a","c")]=(1,1)
        before=replay(rows,target)
        rows[(target,"a","b")]=(9,9)
        after=replay(rows,target)
        self.assertEqual(before[0][:3],after[0][:3])
        self.assertEqual(len(before),1)
        self.assertEqual(before[0][1:3],(2.,1.))
    def test_source_failure(self):
        def fail(url):raise OSError("offline")
        rows,sources=collect("E0",[2020,2021],fail)
        self.assertEqual(rows,[])
        self.assertTrue(all(s["status"]=="unavailable" for s in sources))
        self.assertEqual(len(LEAGUES),22)
    def test_market_holdout(self):
        rows=[(date(2021,8,1),1.,1.,1,0),(date(2021,8,2),1.,1.,2,1)]
        out=market_report(rows,date(2021,8,2))
        self.assertEqual(out["over25"]["tested"],1)
        self.assertEqual(out["over25"]["baselineBrier"],1.)
if __name__=="__main__":unittest.main()

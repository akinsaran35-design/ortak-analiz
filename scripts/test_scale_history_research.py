import unittest
from datetime import date
from unittest.mock import patch
from scale_history_research import extra_parse,extra_source,training_windows

class ScaleTests(unittest.TestCase):
    def test_extra_schema_and_duplicates(self):
        raw=b"Date,Home,Away,HG,AG,League\n01/08/2021,A,B,2,1,L1\n01/08/2021,A,B,3,1,L1\n01/08/2021,A,B,2,1,L2\n01/08/2021,A,B,2,1,L2\n2022-08-01,C,D,0,0,L1\n01/08/2020,E,F,1,0,L1\n"
        rows,invalid,conflicts=extra_parse(raw,date(2021,7,1),date(2023,7,1))
        self.assertEqual((len(rows),invalid,conflicts),(2,0,1))
    def test_failure_is_not_counted(self):
        r=extra_source("ARG",date(2021,7,1),date(2023,7,1),lambda _:b"unrecognized")
        self.assertEqual((r["status"],r["matches"]),("unavailable",0))
    def test_matched_test_windows(self):
        rows=[(date(y,8,1),{},1,0) for y in range(2015,2027)]
        calls=[]
        def stub(rows,selection,test):
            calls.append((rows,selection,test))
            return dict(counts={"n":len(rows)})
        with patch("scale_history_research.compare",stub):training_windows(rows,2026)
        self.assertEqual([len(x[0]) for x in calls],[10,5])
        self.assertEqual(calls[0][1:],calls[1][1:])
        self.assertEqual([r for r in calls[0][0] if r[0]>=calls[0][1]],[r for r in calls[1][0] if r[0]>=calls[1][1]])
if __name__=="__main__":unittest.main()

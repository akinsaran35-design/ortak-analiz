import unittest
from datetime import date
from combined_history_research import metric_coverage,combine,ADDITIONAL,LEAGUES
class CombinedTests(unittest.TestCase):
    def test_metric_inventory(self):
        raw=b"Date,HomeTeam,AwayTeam,FTHG,FTAG,HS,AS,HST,AST,HC,AC,HY,AY,HR,AR,HTHG,HTAG\n01/08/21,A,B,2,1,10,6,4,2,4,2,2,1,0,0,1,0\n01/08/21,A,B,2,1,10,6,4,2,4,2,2,1,0,0,1,0\n02/08/21,C,D,0,0,,,,,,,,,,,1,0\n03/08/21,E,F,2,1,10,6,4,2,4,2,2,1,0,0,1,0\n03/08/21,E,F,2,1,11,6,4,2,4,2,2,1,0,0,1,0\n"
        m=metric_coverage(raw,2021)
        self.assertEqual(m["matches"],3)
        self.assertEqual(m["metricConflicts"],1)
        self.assertEqual(m["metrics"]["halfTimeGoals"],1)
        self.assertEqual(m["metrics"]["shots"],1)
        self.assertEqual(m["metrics"]["corners"],1)
    def test_combination(self):
        r=(date(2021,7,1),{},1,0)
        self.assertEqual(combine({"E0":[r]},{"USA:mls":[r],"empty":[]}),([r,r],2))
        with self.assertRaises(ValueError):combine({"E0":[r]},{"E0":[r]})
        self.assertFalse(set(ADDITIONAL)&set(LEAGUES))
if __name__=="__main__":unittest.main()

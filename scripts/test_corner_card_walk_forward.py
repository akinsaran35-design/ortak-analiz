import unittest,math
from datetime import date,timedelta
from corner_card_walk_forward import parse,tail,experiment

class Tests(unittest.TestCase):
    def test_parse_no_imputation(self):
        raw=b"Date,HomeTeam,AwayTeam,FTHG,FTAG,HC,AC,HY,AY\n01/08/25,A,B,0,0,6,4,2,3\n02/08/25,C,D,1,0,,5,0,2\n03/08/25,E,F,2,0,5,5,1,1\n03/08/25,E,F,2,0,5,5,1,1\n"
        rows,quality=parse(raw,"2526","corners_over95")
        self.assertEqual(rows,[(date(2025,8,1),"A","B",10)])
        self.assertEqual(quality,{"invalidRows":1,"duplicateFixtures":1})
        cards,_=parse(raw,"2526","home_yellow_under25")
        self.assertEqual([r[3] for r in cards],[2,0])
    def test_home_away_separate(self):
        raw=b"Date,HomeTeam,AwayTeam,FTHG,FTAG,HC,AC,HY,AY\n01/08/25,A,B,1,0,6,3,1,4\n02/08/25,B,A,2,1,2,8,4,1\n"
        for market,counts in (("corners_home_over45",[6,2]),("corners_away_over45",[3,8]),("home_yellow_under25",[1,4]),("away_yellow_under25",[4,1])):
            rows,_=parse(raw,"2526",market)
            self.assertEqual([r[3] for r in rows],counts)
        training=[(date(2024,8,1)+timedelta(days=i),"A","B",2) for i in range(80)]
        rows=training+[(date(2025,8,1),"A","B",1),(date(2025,8,1),"C","B",2)]
        for market in ("home_yellow_under25","away_yellow_under25"):
            result=experiment(rows,market)
            self.assertEqual(result["positive"],2)
            self.assertEqual(result["models"]["league_poisson"]["correct"],2)
    def test_distribution(self):
        self.assertAlmostEqual(tail(2,1),1-math.exp(-2))
        self.assertAlmostEqual(tail(2,2,1),4/9)
        self.assertTrue(0<=tail(10,10,.2)<=1)
    def test_same_day_no_leakage(self):
        training=[(date(2024,8,1)+timedelta(days=i),"A","B",8) for i in range(80)]
        day=date(2025,8,1)
        a=experiment(training+[(day,"A","B",2),(day,"A","C",20)],"corners_over95")
        b=experiment(training+[(day,"A","C",20),(day,"A","B",2)],"corners_over95")
        self.assertEqual(a,b)
        self.assertEqual(a["tested"],2)
        self.assertEqual(a["positive"],1)
        self.assertEqual(experiment(training[:79]+[(day,"A","B",12)],"corners_over95")["tested"],0)
    def test_missing_columns(self):
        rows,q=parse(b"Date,HomeTeam,AwayTeam,FTHG,FTAG\n","2526","yellow_total_over45")
        self.assertEqual(rows,[])
        self.assertEqual(q["missingColumns"],["AY","HY"])

if __name__=="__main__":unittest.main()

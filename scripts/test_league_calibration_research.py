import unittest
from datetime import date,timedelta
from league_calibration_research import compare,fit
class LeagueCalibrationTests(unittest.TestCase):
    def test_final_data_not_used_to_choose(self):
        d=date(2022,7,1)
        p=dict(legacy=(1.,1.),league_prior=(1.2,1.1),team_strength=(1.4,1.),weighted_strength=(1.6,1.2),opponent_adjusted=(1.2,1.3),opponent_blend=(1.4,1.25))
        rows=[(d+timedelta(days=i),p,i%3,(i+1)%3) for i in range(420)]
        selection=d+timedelta(days=200);test=d+timedelta(days=310)
        a=compare({"a":rows,"b":rows},selection,test)
        altered=[r if r[0]<test else (r[0],r[1],0,0) for r in rows]
        b=compare({"a":altered,"b":altered},selection,test)
        self.assertEqual(a["counts"],dict(training=400,selection=220,test=220))
        for m,v in a["markets"].items():
            self.assertEqual(v["globalModel"],b["markets"][m]["globalModel"])
            for k,l in v["leagues"].items():
                self.assertEqual(l["selected"],b["markets"][m]["leagues"][k]["selected"])
                self.assertEqual(l["selection"],b["markets"][m]["leagues"][k]["selection"])
            self.assertEqual(v["overall"]["league_selected"]["tested"],220)
    def test_empty_bins_shrink_to_parent(self):
        d=date(2022,7,1)
        bins=fit([(d,{"legacy":(1.,1.)},1,0)],"legacy",1,[.4]*10,80)
        self.assertEqual(bins[0],.4)
        self.assertTrue(all(0<=p<=1 for p in bins))
    def test_empty(self):
        self.assertEqual(compare({},date(2024,7,1),date(2025,7,1))["status"],"insufficient_data")
if __name__=="__main__":unittest.main()

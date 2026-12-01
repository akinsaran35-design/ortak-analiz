import unittest
from datetime import date,timedelta
from corner_card_calibration import observations,fit,calibrated,compare,metrics,bin_index

class TestCalibration(unittest.TestCase):
    def test_bin(self):
        self.assertEqual(bin_index(1),9)
        self.assertEqual(bin_index(0),0)
        self.assertEqual(calibrated(.8,fit([{"p":.8,"y":0}]*10,"p")),.8)
        self.assertAlmostEqual(calibrated(.8,fit([{"p":.8,"y":0}]*100,"p")),.4)
    def test_no_same_day_leak(self):
        train=[(date(2024,8,1)+timedelta(days=i),"A","B",8) for i in range(80)]
        day=date(2025,8,1)
        a=observations(train+[(day,"A","B",2),(day,"A","C",20)],"corners_over95","en.1",day+timedelta(days=1))
        self.assertEqual(len(a),2)
        self.assertEqual(a[0]["base"],a[1]["base"])
        self.assertEqual(a[0]["league_poisson"],a[1]["league_poisson"])
        self.assertEqual(observations(train+[(day,"A","B",2)],"corners_over95","en.1",day),[])
    def test_current_outcomes_do_not_select_model(self):
        def row(day,y):
            return {"day":day,"league":"en.1","y":y,"base":.5,"league_poisson":.6,"team_poisson":.9,"team_negative_binomial":.8}
        train=[row(date(2025,8,1),1)]*100
        a=compare(train+[row(date(2026,8,1),0)])
        b=compare(train+[row(date(2026,8,1),1)])
        self.assertEqual(a["selectedByPreviousSeason"],"team_poisson")
        self.assertEqual(a["selectedByPreviousSeason"],b["selectedByPreviousSeason"])
        self.assertEqual(a["testRows"],1)
        self.assertFalse(a["productionEnabled"])
    def test_metrics(self):
        r=metrics([{"y":1},{"y":0}],lambda r:.5)
        self.assertAlmostEqual(r["brier"],.25)
        self.assertAlmostEqual(r["ece"],0)
        self.assertEqual(r["correct"]+r["incorrect"],2)

if __name__=="__main__":unittest.main()

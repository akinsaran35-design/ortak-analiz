import unittest
from datetime import date
from warehouse_window_recency import weights,choose_window,prepare

class WindowTests(unittest.TestCase):
    def test_weights_prior_only(self):
        rows=[(date(2018,7,1),),(date(2021,7,1),),(date(2024,6,30),)]
        w=weights(rows,date(2024,7,1),3)
        self.assertAlmostEqual(float(w.mean()),1)
        self.assertTrue(w[0]<w[1]<w[2])
        self.assertAlmostEqual(w[1]/w[0],2,places=2)
        with self.assertRaises(ValueError):weights([(date(2024,7,1),)],date(2024,7,1),3)
    def test_selection_only(self):
        metrics={"five_year":{"tested":200,"brier":.23},"ten_year":{"tested":200,"brier":.22}}
        self.assertEqual(choose_window(metrics),"ten_year")
        self.assertIsNone(choose_window({"five_year":{"tested":149,"brier":.1}}))
    def test_common_match_keys(self):
        from unittest.mock import patch
        def mock_replay(rows,first,include_identity):
            return [(d,{},*score,h,a) for (d,h,a),score in rows.items() if d>=first]
        groups={"en.1":{(date(y,8,1),"a","b"):(2,1) for y in range(2012,2026)}}
        with patch("warehouse_window_recency.replay",mock_replay):
            parts,common=prepare(groups,date(2026,7,1),date(2024,7,1))
        self.assertEqual(len(common),2)
        self.assertEqual({k[1].year for k in common},{2024,2025})
        self.assertGreater(len(parts["fifteen_year"]),len(parts["five_year"]))
if __name__=="__main__":unittest.main()

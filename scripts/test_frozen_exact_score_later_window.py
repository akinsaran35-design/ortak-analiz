import unittest
from frozen_exact_score_later_window import window,compare,MODELS,START,STOP
from extra_league_training_inventory import END
from datetime import timedelta
from unittest.mock import patch

class FrozenWindowTests(unittest.TestCase):
    def test_exclusive_dates(self):
        self.assertEqual(START,END)
        dates=[START-timedelta(days=1),START,STOP-timedelta(days=1),STOP]
        rows=[{"date":d.isoformat()} for d in dates]
        self.assertEqual(window(rows),rows[1:3])
    def test_frozen_and_insufficient(self):
        r=compare([])
        self.assertFalse(r["refitted"])
        self.assertFalse(r["independentValidation"])
        self.assertFalse(r["prospectiveValidation"])
        self.assertEqual(r["status"],"insufficient_data")
        self.assertEqual(MODELS["venueDixonColes"],("venue",.5,-.05))
    def test_excludes_earlier_outcomes(self):
        rows=[{"date":START.isoformat(),"league":"sco.1"}]*300
        earlier={"date":(START-timedelta(days=1)).isoformat(),"league":"sco.1"}
        with patch("frozen_exact_score_later_window.prepare",return_value=[earlier]+rows),patch("frozen_exact_score_later_window.evaluate",return_value={}) as e:
            r=compare([])
            self.assertEqual(r["tested"],300)
            self.assertEqual(r["status"],"evaluated")
            self.assertEqual(e.call_count,len(MODELS))
            self.assertTrue(all(call.args[0]==rows for call in e.call_args_list))
if __name__=="__main__":unittest.main()

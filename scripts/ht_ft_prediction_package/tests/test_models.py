"""
Unit tests for the new HT/FT and half-time market models.
Tests data sufficiency (PAS), probability integrity (sum ~1, no inflation),
and basic metric functions.
"""
import unittest
import sys
import os
import pandas as pd
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from features import get_features_for_match, compute_team_stats
from models.predictor import get_ui_display, top_two_htft, predict_all_models
from models.poisson_model import predict_poisson, compute_all_markets
from backtest import brier_score, log_loss, actual_htft


class TestFeaturesAndPAS(unittest.TestCase):
    def setUp(self):
        # Minimal history
        self.history = pd.DataFrame({
            "date": pd.date_range("2024-01-01", periods=20),
            "home": ["TeamA", "TeamB"] * 10,
            "away": ["TeamB", "TeamA"] * 10,
            "ft_hg": [1, 0] * 10,
            "ft_ag": [0, 1] * 10,
            "ht_hg": [1, 0] * 10,
            "ht_ag": [0, 0] * 10,
            "sh_hg": [0, 0] * 10,
            "sh_ag": [0, 1] * 10,
        })

    def test_insufficient_data_returns_pas(self):
        short = self.history.iloc[:3]
        features = get_features_for_match(short, "TeamA", "TeamB")
        self.assertFalse(features["sufficient_data"])
        ui = get_ui_display(features)
        self.assertEqual(ui["status"], "PAS")

    def test_sufficient_data_produces_probs(self):
        features = get_features_for_match(self.history, "TeamA", "TeamB")
        # May or may not be sufficient depending on counts; force for test
        features["sufficient_data"] = True
        features["home_form7"] = {"matches": 7, "ht_goals_scored": 0.6, "sh_goals_scored": 0.8}
        features["away_form7"] = {"matches": 7, "ht_goals_scored": 0.4, "sh_goals_scored": 0.5}
        features["home_coeff"] = {"home_att_ht": 1.1, "home_def_ht": 0.9, "home_att_sh": 1.0, "home_def_sh": 1.0, "matches_home": 5}
        features["away_coeff"] = {"away_att_ht": 0.9, "away_def_ht": 1.1, "away_att_sh": 1.0, "away_def_sh": 1.0, "matches_away": 5}
        result = predict_all_models(features)
        self.assertEqual(result["status"], "OK")
        self.assertIn("top_two", result["ui"])
        self.assertEqual(len(result["ui"]["top_two"]), 2)


class TestProbabilities(unittest.TestCase):
    def test_htft_probs_sum_to_one(self):
        rates = {"ht_home": 0.6, "ht_away": 0.4, "sh_home": 0.8, "sh_away": 0.5}
        markets = compute_all_markets(rates)
        total = sum(markets["ht_ft"].values())
        self.assertAlmostEqual(total, 1.0, places=3)

    def test_no_probability_inflation(self):
        features = {
            "sufficient_data": True,
            "home_form7": {"matches": 8, "ht_goals_scored": 0.5, "sh_goals_scored": 0.7},
            "away_form7": {"matches": 8, "ht_goals_scored": 0.45, "sh_goals_scored": 0.6},
            "home_coeff": {"home_att_ht": 1.0, "home_def_ht": 1.0, "home_att_sh": 1.0, "home_def_sh": 1.0, "matches_home": 4},
            "away_coeff": {"away_att_ht": 1.0, "away_def_ht": 1.0, "away_att_sh": 1.0, "away_def_sh": 1.0, "matches_away": 4},
        }
        ui = get_ui_display(features)
        for item in ui.get("top_two", []):
            self.assertLessEqual(item["probability"], 0.5)  # realistic upper bound for a single combo
            self.assertGreater(item["probability"], 0.01)

    def test_top_two_ordered(self):
        probs = {"HH": 0.25, "DD": 0.18, "AA": 0.12, "HD": 0.10}
        top = top_two_htft(probs)
        self.assertGreaterEqual(top[0]["probability"], top[1]["probability"])


class TestMetrics(unittest.TestCase):
    def test_brier_and_logloss(self):
        probs = [0.7, 0.3, 0.8]
        outs = [1, 0, 1]
        self.assertLess(brier_score(probs, outs), 0.2)
        self.assertGreater(log_loss(probs, outs), 0.0)

    def test_actual_htft(self):
        row = pd.Series({"ht_hg": 1, "ht_ag": 0, "ft_hg": 2, "ft_ag": 1})
        self.assertEqual(actual_htft(row), "HH")
        row2 = pd.Series({"ht_hg": 0, "ht_ag": 0, "ft_hg": 1, "ft_ag": 1})
        self.assertEqual(actual_htft(row2), "DD")


if __name__ == "__main__":
    unittest.main()

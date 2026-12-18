import unittest
from datetime import date, timedelta
from expanded_forecasts import forecast

class ForecastTests(unittest.TestCase):
    def setUp(self):
        self.cutoff = date(2026, 12, 16)
        self.rows = []
        for i in range(6):
            d = (self.cutoff - timedelta(days=i+1)).isoformat()
            self.rows.append((str(i), d, "1", "3", 2, 1))
            self.rows.append((str(i+10), d, "4", "2", 1, 2))

    def test_valid(self):
        r = forecast(self.rows, "1", "2", self.cutoff)
        self.assertIsNotNone(r)
        self.assertEqual(r["expectedGoals"], {"home": 1.5, "away": 1.5})
        self.assertEqual(r["identitySource"], "ESPN numeric team IDs")
        self.assertEqual(r["historySource"], "ESPN")
        self.assertFalse(r["scoresIndependentlyCorroborated"])
        self.assertFalse(r["dixonColesRhoFitted"])
        self.assertEqual(r["poisson"], r["dixonColes"])
        self.assertEqual(r["markets"], r["poisson"])
        self.assertFalse(r["productionEnabled"])
        self.assertFalse(r["modelCalibrated"])
        self.assertFalse(r["bettingRecommendation"])
        for p in r["markets"].values():
            self.assertTrue(0 <= p <= 100)
        self.assertAlmostEqual(r["markets"]["KG Var"] + r["markets"]["KG Yok"], 100)
        self.assertAlmostEqual(r["markets"]["2.5 Üst"] + r["markets"]["2.5 Alt"], 100)

    def test_insufficient(self):
        self.assertIsNone(forecast([], "1", "2", self.cutoff))

    def test_same_team(self):
        self.assertIsNone(forecast(self.rows, "1", "1", self.cutoff))

    def test_non_numeric_provider_ids_are_rejected(self):
        self.assertIsNone(forecast(self.rows, "Home FC", "2", self.cutoff))
        self.assertIsNone(forecast(self.rows, "1", "Away FC", self.cutoff))

    def test_dixon_coles_fit_uses_only_pre_cutoff_rows(self):
        rows = []
        for i in range(18):
            day = (self.cutoff - timedelta(days=i+1)).isoformat()
            rows.append((str(i), day, "1", "3", 2, 1))
            rows.append((str(i+18), day, "4", "2", 1, 2))
        r = forecast(rows, "1", "2", self.cutoff)
        future = ("999", self.cutoff.isoformat(), "1", "2", 30, 0)
        with_future = forecast(rows + [future], "1", "2", self.cutoff)
        self.assertTrue(r["dixonColesRhoFitted"])
        self.assertEqual(r["trainingMatches"], 36)
        self.assertEqual(r["trainingThrough"], (self.cutoff - timedelta(days=1)).isoformat())
        self.assertIn("1.5 Üst", r["dixonColes"])
        self.assertEqual(with_future, r)

    def test_stale(self):
        self.assertIsNone(forecast(self.rows, "1", "2", self.cutoff + timedelta(days=30)))

    def test_future(self):
        self.assertIsNone(forecast(self.rows, "1", "2", self.cutoff - timedelta(days=10)))

    def test_duplicate(self):
        a = forecast(self.rows, "1", "2", self.cutoff)
        b = forecast(self.rows + self.rows, "1", "2", self.cutoff)
        self.assertEqual(a, b)

    def test_conflict(self):
        row = self.rows[0]
        bad = row[:4] + (9, 9)
        self.assertIsNone(forecast(self.rows + [bad], "1", "2", self.cutoff))

if __name__ == "__main__":
    unittest.main()

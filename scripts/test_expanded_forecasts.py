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

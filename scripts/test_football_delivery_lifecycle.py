import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from daily_virtual_coupon_archive import capture, evaluate, main
from exact_score_preview_archive import MODEL, merge
from independent_fixtures import EXTRA_COMPETITIONS, build_report
from league_config import LEAGUES
from scoreboard_snapshot import TR


def forecast(now):
    kickoff = now + timedelta(hours=5)
    return {
        "date": now.date().isoformat(),
        "league": "Almanya Bundesliga",
        "match": "Archive Test Home – Archive Test Away",
        "eventId": "12345",
        "kickoff": kickoff.isoformat(),
        "generatedAt": (now - timedelta(minutes=30)).isoformat(),
        "historyCutoffExclusive": now.date().isoformat(),
        "expectedGoals": [1.8, 0.9],
        "topScores": [
            {"score": [1, 0], "probability": 0.2},
            {"score": [1, 1], "probability": 0.15},
            {"score": [2, 0], "probability": 0.1},
        ],
    }


class FootballDeliveryLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 18, 12, tzinfo=TR)

    def test_five_day_schedule_includes_saudi_with_complete_coverage(self):
        start = self.now.date()
        codes = {code for _, code, _ in LEAGUES} | set(EXTRA_COMPETITIONS)
        snapshots = []
        saudi_dates = {start.isoformat(), (start + timedelta(days=4)).isoformat()}
        for offset in range(7):
            day = (start + timedelta(days=offset)).isoformat()
            groups = [
                {"league": code, "leagueName": name, "error": None, "invalid": 0, "rows": []}
                for name, code, _ in LEAGUES
            ]
            groups.extend(
                {"league": code, "leagueName": name, "error": None, "invalid": 0, "rows": []}
                for code, name in EXTRA_COMPETITIONS.items()
            )
            if day in saudi_dates:
                saudi = next(group for group in groups if group["league"] == "ksa.1")
                saudi["rows"].append({
                    "eventId": str(90000 + offset),
                    "home": "Saudi Home",
                    "away": "Saudi Away",
                    "kickoff": f"{day}T18:00:00+03:00",
                    "state": "pre",
                    "status": "STATUS_SCHEDULED",
                })
            snapshots.append({"date": day, "groups": groups})

        report = build_report(self.now, snapshots)
        coverage = {(row["date"], row["code"]): row["healthy"] for row in report["coverage"]}
        five_days = [(start + timedelta(days=offset)).isoformat() for offset in range(5)]
        self.assertTrue(all(coverage[(day, code)] for day in five_days for code in codes))
        self.assertEqual(len(report["coverage"]), len(codes) * 7)
        self.assertEqual([row["date"] for row in report["rows"]], sorted(saudi_dates))

    def test_started_and_finished_predictions_remain_in_archive(self):
        started = {
            "date": "2026-12-18",
            "kickoff": "2026-12-18T11:00:00+03:00",
            "result": None,
            "markets": {"1.5 Üst": 65},
        }
        finished = {
            "date": "2026-12-17",
            "kickoff": "2026-12-17T20:00:00+03:00",
            "result": [2, 0],
            "resultSources": ["https://scores.example/a", "https://scores.example/b"],
        }
        old = {"records": {"de.1|started": started, "de.1|finished": finished}}
        preview = {"mode": "research_only", "model": MODEL, "productionApproved": False, "forecasts": []}
        self.assertEqual(merge(old, preview, self.now), old["records"])

    def test_coupon_generation_archive_save_and_verified_settlement(self):
        row = forecast(self.now)
        preview = {
            "mode": "research_only",
            "model": MODEL,
            "productionApproved": False,
            "forecasts": [row],
        }
        records = capture({}, preview, self.now)
        saved = capture(records, preview, self.now + timedelta(minutes=30))
        self.assertEqual(saved, records)
        key = self.now.date().isoformat() + "|1.5 Üst"
        self.assertIn(key, records)

        evidence = {
            "date": row["date"],
            "league": "de.1",
            "home": "Archive Test Home",
            "away": "Archive Test Away",
            "result": [2, 0],
            "sources": ["https://scores.example/a", "https://results.example/b"],
            "acceptedAt": "2026-12-19T12:00:00+03:00",
        }
        report = evaluate(
            records,
            {"verifiedEvidence": [evidence]},
            self.now + timedelta(days=2),
        )
        self.assertEqual(report["outcomes"][key]["status"], "won")
        self.assertEqual(report["outcomes"][key]["legs"][0]["result"], [2, 0])
        self.assertEqual(report["byMarket"]["1.5 Üst"]["won"], 1)

    def test_coupon_main_persists_archive_and_performance(self):
        row = forecast(self.now)

        class FixedDatetime(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 12, 18, 12, tzinfo=TR).astimezone(tz or TR)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "current_exact_score_preview.json").write_text(json.dumps({
                "mode": "research_only",
                "model": MODEL,
                "productionApproved": False,
                "forecasts": [row],
            }))
            (root / "exact_score_preview_performance.json").write_text(
                json.dumps({"verifiedEvidence": []})
            )
            previous = Path.cwd()
            try:
                os.chdir(root)
                with patch("daily_virtual_coupon_archive.datetime", FixedDatetime):
                    main()
            finally:
                os.chdir(previous)
            archive = json.loads((root / "daily_virtual_coupon_archive.json").read_text())
            performance = json.loads((root / "daily_virtual_coupon_performance.json").read_text())

        self.assertIn(self.now.date().isoformat() + "|1.5 Üst", archive["records"])
        self.assertEqual(performance["mode"], "research_only")
        self.assertEqual(performance["byMarket"]["1.5 Üst"]["recorded"], 1)


if __name__ == "__main__":
    unittest.main()

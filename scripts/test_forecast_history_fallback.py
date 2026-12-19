import unittest
from datetime import date
from forecast_history_fallback import history_fallback, fixture_keys


class HistoryFallbackTest(unittest.TestCase):

    def test_cutoff_season_identity_and_conflicts(self):
        raw = (
            "Date,HomeTeam,AwayTeam,FTHG,FTAG\n"
            "10/08/2026,Hull,Nott'm Forest,2,1\n"
            "11/08/2026,Hull,Arsenal,0,0\n"
            "12/08/2026,Hull,Arsenal,1,0\n"
            "12/08/2026,Hull,Arsenal,2,0\n"
            "29/11/2026,Hull,Arsenal,4,0\n"
            "30/11/2026,Hull,Arsenal,5,0\n"
            "15/05/2026,Hull,Arsenal,3,0\n"
            "15/05/2025,Hull,Arsenal,1,0\n"
        ).encode()

        requested = []

        def reader(url):
            requested.append(url)
            return raw

        history, url = history_fallback(
            "İngiltere Premier Lig",
            "en.1",
            date(2026, 11, 29),
            reader
        )

        self.assertEqual(len(history), 3)
        self.assertEqual(history[0][0], date(2026, 5, 15))
        self.assertEqual(history[0][-2:], (3, 0))
        self.assertEqual(history[1][1], "hull city")
        self.assertEqual(history[2][-2:], (0, 0))
        self.assertEqual(len(requested), 2)
        self.assertTrue(requested[0].endswith("/2526/E0.csv"))
        self.assertTrue(requested[1].endswith("/2627/E0.csv"))
        self.assertEqual(url, " | ".join(requested))

        self.assertEqual(
            fixture_keys(
                "Hull City AFC",
                "Nottingham Forest FC",
                "İngiltere Premier Lig",
                "en.1"
            ),
            ("hull city", "nottingham forest")
        )

    def test_known_german_french_and_turkish_names(self):
        self.assertEqual(
            fixture_keys("FC Bayern München", "SC Paderborn 07",
                         "Almanya Bundesliga", "de.1"),
            ("bayern munich", "paderborn 07")
        )
        self.assertEqual(
            fixture_keys("SV 07 Elversberg", "VfB Stuttgart",
                         "Almanya Bundesliga", "de.1"),
            ("sv elversberg", "vfb stuttgart")
        )
        self.assertEqual(
            fixture_keys("ES Troyes AC", "Olympique Lyonnais",
                         "Fransa Ligue 1", "fr.1"),
            ("troyes", "lyon")
        )
        self.assertEqual(
            fixture_keys("Amed SFK", "Alanyaspor",
                         "Türkiye Süper Lig", "tr.1"),
            ("amed", "alanyaspor")
        )

    def test_recent_reconciliation(self):
        from historical_source_quality import reconciled_research_history
        cutoff=date(2026,12,19)
        common=[(date(2026,10,i),"a","b",1,0) for i in range(1,6)]
        recent=(date(2026,12,15),"a","c",0,0)
        old=(date(2026,11,1),"b","c",2,0)
        conflict=(date(2026,12,14),"a","b",1,0)
        rows,audit=reconciled_research_history(common+[conflict],common+[recent,old,(*conflict[:3],2,0)],cutoff)
        self.assertEqual(rows,common+[recent])
        self.assertEqual(audit["singleSourceRecentRows"],1)
        rows,audit=reconciled_research_history([], [recent],cutoff)
        self.assertEqual(rows,[])

    def test_bad_schema_rejected(self):
        with self.assertRaises(ValueError):
            history_fallback(
                "İngiltere Premier Lig",
                "en.1",
                date(2026, 11, 29),
                lambda _: b"invalid"
            )


if __name__ == "__main__":
    unittest.main()

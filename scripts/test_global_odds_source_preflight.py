import unittest
from urllib.error import HTTPError
from global_odds_source_preflight import run, odds_papi_catalog, oddfeeds_catalog, probe

class GlobalSourcePreflightTests(unittest.TestCase):
    def test_disabled_and_missing_keys_do_not_call_network(self):
        def forbidden(req):
            self.fail("unexpected request")
        self.assertEqual(run(False, {"ODDSPAPI_API_KEY":"test"}, forbidden)["providers"]["OddsPapi"]["status"], "disabled")
        self.assertEqual(run(True, {}, forbidden)["providers"]["OddFeeds"]["status"], "missing_key")
    def test_provider_catalog_is_not_verified_odds(self):
        report = run(True, {"ODDSPAPI_API_KEY":"test"}, lambda req: [
            {"slug":"a","bookmakerName":"A","liveOdds":True,"cloneOf":None},
            {"slug":"b","bookmakerName":"B","liveOdds":None,"cloneOf":"A"}])
        metrics = report["providers"]["OddsPapi"]["metrics"]
        self.assertEqual(metrics["catalogEntries"], 2)
        self.assertEqual(metrics["declaredCloneEntries"], 1)
        self.assertIsNone(metrics["bookmakerCountryCoverage"])
        self.assertFalse(report["oddsCollectionVerified"])
        self.assertFalse(report["productionEnabled"])
    def test_no_country_allowlist_and_separate_fixture_geography(self):
        data = {"status":"ok","data":[
            {"id":1,"name":"Poland","prematch_leagues_cnt":2,"inplay_leagues_cnt":0},
            {"id":2,"name":"Belarus","prematch_leagues_cnt":1,"inplay_leagues_cnt":0},
            {"id":3,"name":"Kenya","prematch_leagues_cnt":0,"inplay_leagues_cnt":0}]}
        metrics = oddfeeds_catalog(data)
        self.assertEqual(metrics["fixtureCountryEntries"], 3)
        self.assertEqual(metrics["fixtureCountriesWithPrematchLeagues"], 2)
        self.assertIsNone(metrics["bookmakerCountryCoverage"])
    def test_duplicate_identity_rejected(self):
        row = {"slug":"a","bookmakerName":"A","liveOdds":False}
        with self.assertRaises(ValueError):
            odds_papi_catalog([row,row])
    def test_unknown_response_not_zero(self):
        self.assertIsNone(probe("OddsPapi","key",lambda req: {})["metrics"])
    def test_http_error_sanitized(self):
        def denied(req):
            raise HTTPError(req.full_url, 429, "quota", {}, None)
        self.assertEqual(probe("OddsPapi","secret",denied), {"status":"http_429","metrics":None})

    def test_combined_catalogs_never_add_incompatible_counts(self):
        def reader(req):
            if "oddspapi.io" in req.full_url:
                return [{"slug":"a","bookmakerName":"A","liveOdds":True}]
            return {"status":"ok","data":[{"id":1,"name":"Kenya","prematch_leagues_cnt":3,"inplay_leagues_cnt":0}]}
        report = run(True, {"ODDSPAPI_API_KEY":"x","ODDFEEDS_API_KEY":"y"}, reader)
        combined = report["combined"]
        self.assertEqual(combined["status"], "dual_catalog")
        self.assertIsNone(combined["uniqueBookmakers"])
        self.assertIsNone(combined["verifiedForeignBookmakers"])
        self.assertFalse(combined["combinedOddsAvailable"])
    def test_single_catalog_survives_other_provider_failure(self):
        def reader(req):
            if "oddspapi.io" in req.full_url:
                raise HTTPError(req.full_url, 429, "quota", {}, None)
            return {"status":"ok","data":[{"id":1,"name":"Brazil","prematch_leagues_cnt":3,"inplay_leagues_cnt":0}]}
        combined = run(True, {"ODDSPAPI_API_KEY":"x","ODDFEEDS_API_KEY":"y"}, reader)["combined"]
        self.assertEqual(combined["status"], "single_catalog")
        self.assertTrue(combined["fallbackCatalogAvailable"])
        self.assertFalse(combined["oddsFallbackVerified"])
    def test_empty_catalog_is_not_usable(self):
        combined = run(True, {"ODDSPAPI_API_KEY":"x"}, lambda req: [])["combined"]
        self.assertEqual(combined["status"], "no_usable_catalog")
        self.assertFalse(combined["fallbackCatalogAvailable"])

if __name__ == "__main__":
    unittest.main()

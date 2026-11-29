import json,unittest
from team_logo_catalog import build
from league_config import LEAGUES
class CatalogTest(unittest.TestCase):
    def test_prior_alias_is_revalidated(self):
        label="Almanya Bundesliga"
        url="https://a.espncdn.com/i/teamlogos/soccer/500/137.png"
        prior={"version":1,"source":"ESPN team directory","leagues":{label:{"SV Werder Bremen":{"id":"137","url":url},"Bremen":{"id":"999","url":"https://a.espncdn.com/i/teamlogos/soccer/500/999.png"}}}}
        entry={"id":"137","displayName":"Werder Bremen","shortDisplayName":"Werder Bremen","logos":[{"href":url}]}
        payload=json.dumps({"sports":[{"leagues":[{"teams":[{"team":entry}]}]}]}).encode()
        result=build({"upcoming":[]},reader=lambda u:payload,previous=prior)
        self.assertEqual(result["leagues"][label]["SV Werder Bremen"]["id"],"137")
        self.assertNotIn("Bremen",result["leagues"][label])
        self.assertEqual(result["leagues"][label]["Werder Bremen"]["id"],"137")
        self.assertEqual(result["coverage"][label]["matched"],0)
if __name__=="__main__":unittest.main()

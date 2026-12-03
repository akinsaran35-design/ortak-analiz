import unittest
from four_source_coverage import probe,xgmind,XGM,OP,SB
class Coverage(unittest.TestCase):
    def test_missing_key_and_fail_closed(self):
        def read(url,headers):
            if url==XGM:return b"bad"
            if url==OP:return b'{"matches.parquet":"hash"}'
            if url==SB:return b'[{"competition_id":1,"season_id":2}]'
            raise AssertionError("unexpected request")
        d=probe(read)
        self.assertEqual(d["sources"]["PitchAPI"]["status"],"key_required")
        self.assertEqual(d["sources"]["XG Mind"]["status"],"unavailable_or_invalid")
        self.assertEqual(d["sources"]["StatsBomb"]["competitionSeasons"],1)
        self.assertFalse(d["productionModelValidated"])
    def test_missing_xg_not_zero_and_duplicate_ids_excluded(self):
        p=b"match_id,match_date,league,home_team,away_team,home_score,away_score,xg_home,xg_away\n1,2020-01-01,L,A,B,1,0,0,1\n2,2020-01-02,L,A,B,1,0,,1\n3,2020-01-03,L,A,B,1,0,1,1\n3,2020-01-03,L,A,B,1,0,1,1\n"
        d=xgmind(p)
        self.assertEqual(d["matches"],2)
        self.assertEqual(d["pairedXg"],1)
        self.assertEqual(d["duplicateIds"],1)
if __name__=="__main__":unittest.main()

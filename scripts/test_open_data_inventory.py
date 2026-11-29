import unittest
from datetime import date
from open_data_inventory import football_rows,statsbomb_inventory
class InventoryTests(unittest.TestCase):
    def test_final_and_conflicts(self):
        def row(h,a,score):return dict(date="2022-08-01",team1=h,team2=a,score={"ft":score})
        doc={"matches":[row("A","B",[1,0]),row("A","B",[2,0]),row("C","D",[0,0]),row("E","F",[None,None]),row("C","D",[0,0])]}
        self.assertEqual(football_rows(doc,date(2022,7,1),date(2023,7,1)),{(date(2022,8,1),"c","d"):(0,0)})
    def test_xg_sample_counts(self):
        def getter(url):
            if url.endswith("competitions.json"):return [dict(competition_id=1,season_id=2)]
            if "/matches/" in url:return [{"match_id":3},{"match_id":3}]
            return [{"type":{"name":"Shot"},"shot":{"statsbomb_xg":.2}},{"type":{"name":"Shot"},"shot":{}},{"type":{"name":"Pass"}}]
        r=statsbomb_inventory(getter)
        self.assertEqual(r["seasons"][0]["matches"],1)
        self.assertEqual(r["samples"][0],dict(matchId=3,shots=2,shotsWithXg=1))
if __name__=="__main__":unittest.main()

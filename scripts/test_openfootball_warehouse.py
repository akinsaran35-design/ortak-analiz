import json,tempfile,unittest
from pathlib import Path
from openfootball_warehouse import build,load
class WarehouseTests(unittest.TestCase):
    def test_deduplicate_pin_and_verify(self):
        def row(d,h,a,s):return dict(date=d,team1=h,team2=a,score={"ft":s})
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/"upstream";dst=Path(tmp)/"warehouse"
            for season,rows in [("2024-25",[row("2024-11-01","A","B",[1,0]),row("2024-11-01","a","b",[1,0]),row("2024-11-02","C","D",[0,0]),row("2024-11-03","E","F",[1,0]),row("2026-11-01","A","B",[2,1])]),("2024",[row("2024-11-03","E","F",[0,1])])]:
                p=src/season;p.mkdir(parents=True)
                (p/"en.1.json").write_text(json.dumps({"matches":rows}))
            revision="a"*40
            m=build(src,dst,revision,2026)
            self.assertEqual(m["rows"],2)
            self.assertEqual(m["groups"][0]["conflictingIdentities"],1)
            self.assertEqual(m["groups"][0]["duplicateRows"],2)
            self.assertEqual(m["revision"],revision)
            self.assertEqual(load(dst)[0],m)
            self.assertEqual(build(src,dst,revision,2026),m)
            p=dst/m["groups"][0]["file"];p.write_bytes(p.read_bytes()+b"broken")
            with self.assertRaises(ValueError):load(dst)
if __name__=="__main__":unittest.main()

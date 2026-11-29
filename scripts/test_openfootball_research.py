import unittest
from datetime import date
from openfootball_research import select_paths,merge_results
class OpenFootballTests(unittest.TestCase):
    def test_explicit_nonoverlap(self):
        tree={"tree":[{"type":"blob","path":p} for p in ("2025-26/tr.2.json","2025-26/tr.1.json","2025-26/en.1.json","2025-26/ch.2.json","2025-26/de.3.json","2001-02/de.3.json")]}
        self.assertEqual(select_paths(tree,2026),["2025-26/de.3.json","2025-26/tr.2.json"])
    def test_cross_file_conflicts(self):
        k=(date(2022,8,1),"a","b")
        g,n=merge_results([("tr.2.json",{k:(1,0)}),("tr.2.json",{k:(2,0)}),("de.3.json",{k:(1,0)})])
        self.assertEqual(n,1)
        self.assertEqual(g["tr.2.json"],{})
        self.assertEqual(g["de.3.json"],{k:(1,0)})
if __name__=="__main__":unittest.main()

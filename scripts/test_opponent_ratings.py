import unittest
from opponent_ratings import OpponentRatings
class RatingTests(unittest.TestCase):
    def test_opponent_adjustment(self):
        r=OpponentRatings()
        for _ in range(20):r.update_day([("strong","weak",4,0)],1.4,1.1)
        self.assertGreater(r.predict("strong","neutral",1.4,1.1)[0],1.4)
        self.assertLess(r.predict("neutral","strong",1.4,1.1)[0],1.4)
    def test_same_day_order(self):
        a,b=OpponentRatings(),OpponentRatings()
        games=[("a","b",3,0),("a","c",1,2)]
        a.update_day(games,1.4,1.1)
        b.update_day(list(reversed(games)),1.4,1.1)
        self.assertEqual(a.attack,b.attack)
        self.assertEqual(a.defense,b.defense)
    def test_bounds(self):
        r=OpponentRatings()
        for _ in range(1000):r.update_day([("a","b",100,0)],1.4,1.1)
        self.assertTrue(all(-1<=x<=1 for x in list(r.attack.values())+list(r.defense.values())))
        self.assertTrue(all(.15<=x<=4 for x in r.predict("a","b",1.4,1.1)))
if __name__=="__main__":unittest.main()

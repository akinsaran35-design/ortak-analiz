import unittest
from datetime import date,timedelta
from prior_match_statistics import parse_metrics,prior_features,FIELDS
from team_strength_research import replay
class PriorStatsTests(unittest.TestCase):
    def test_prior_only_and_missing(self):
        d=date(2021,8,1)
        scores={(d,"a","b"):(2,1),(d,"a","c"):(0,0),(d+timedelta(days=1),"b","a"):(1,0)}
        metrics={(d,"a","b"):{"shots":(10,4)}}
        f=prior_features(scores,metrics)
        self.assertEqual(f[(d,"a","c")][:3],[None,None,0.])
        self.assertEqual(f[(d+timedelta(days=1),"b","a")][:3],[4.,10.,.1])
        self.assertEqual(f[(d+timedelta(days=1),"b","a")][18:21],[10.,4.,.1])
        changed=dict(metrics);changed[(d+timedelta(days=1),"b","a")]={"shots":(99,99)}
        self.assertEqual(f,prior_features(scores,changed))
    def test_invalid_metrics(self):
        raw=b"Date,HomeTeam,AwayTeam,FTHG,FTAG,HS,AS,HST,AST,HTHG,HTAG\n01/08/21,A,B,2,1,5,6,7,3,3,0\n"
        s,m=parse_metrics(raw,2021)
        self.assertEqual(len(s),1)
        self.assertEqual(list(m.values()),[{"shots":(5,6)}])
    def test_identity(self):
        d=date(2021,8,1)
        s={(d+timedelta(days=i),"a","b"):(2,1) for i in range(61)}
        standard=replay(s,d+timedelta(days=60))
        keyed=replay(s,d+timedelta(days=60),include_identity=True)
        self.assertEqual([r[:4] for r in keyed],standard)
        self.assertEqual(keyed[0][4:],("a","b"))
if __name__=="__main__":unittest.main()

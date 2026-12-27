import json
import unittest
from datetime import datetime,timedelta
from multi_league_results import build_report,verified_rows,source_urls,TR,APPROVED,combined_archive,within_window,RETRY_DAYS
from verified_results import settle_verified

class MultiLeagueTests(unittest.TestCase):
    def test_scope_and_source_guards(self):
        now=datetime(2026,11,26,17,tzinfo=TR)
        d="2026-11-25"
        base=dict(date=d,home="A",away="B",recordedAt="2026-11-24T17:00:00+03:00",candidate=.6,result=None)
        archive={"de":dict(base,league="de.1"),"pt":dict(base,league="pt.1")}
        event={"date":"2026-11-25T18:00:00Z","competitions":[{"status":{"type":{"completed":True,"name":"STATUS_FULL_TIME"}},"competitors":[{"homeAway":"home","team":{"displayName":"A"},"score":"2"},{"homeAway":"away","team":{"displayName":"B"},"score":"1"}]}]}
        def reader(url):
            if url==source_urls("de.1",d)[0]: return b"Date,HomeTeam,AwayTeam,FTHG,FTAG\n25/11/26,A,B,2,1\n"
            if url==source_urls("pt.1",d)[0]: return b"Date,HomeTeam,AwayTeam,FTHG,FTAG\n25/11/26,A,B,0,2\n"
            if "open-matchday" in url:return b"date,home,away,ft_home,ft_away,source\n"
            self.assertIn(url,{source_urls("de.1",d)[1],source_urls("pt.1",d)[1]})
            return json.dumps({"events":[event]}).encode()
        report=build_report(archive,now,reader)
        rows=verified_rows(report,now)
        self.assertEqual(len(APPROVED),9)
        self.assertEqual(len(rows),1)
        self.assertEqual(settle_verified(archive,rows,now),1)
        self.assertEqual(archive["de"]["candidate"],.6)
        self.assertIsNone(archive["pt"]["result"])
        self.assertEqual(report["groups"][1]["rows"][0]["status"],"conflict")
        def matching_portugal(url):
            if url==source_urls("pt.1",d)[0]: return b"Date,HomeTeam,AwayTeam,FTHG,FTAG\n25/11/26,A,B,2,1\n"
            return reader(url)
        pt_report=build_report({"pt":archive["pt"]},now,matching_portugal)
        self.assertEqual(settle_verified(archive,verified_rows(pt_report,now),now),1)
        self.assertEqual(archive["pt"]["result"],[2,1])
        self.assertEqual(verified_rows(report,now+timedelta(minutes=31)),[])
        dup=build_report({"x":dict(base,league="de.1"),"y":dict(base,league="de.1")},now,reader)
        self.assertEqual(verified_rows(dup,now),[])
        report["groups"][0]["sources"]=["https://example.org","https://example.net"]
        self.assertEqual(verified_rows(report,now),[])
        self.assertEqual(verified_rows(build_report(archive,now,lambda url:b"bad"),now),[])
    def test_open_matchday_evidence_is_research_only(self):
        now=datetime(2026,11,29,17,tzinfo=TR)
        day="2026-11-27"
        row=dict(date=day,home="A",away="B",league="de.1",result=None)
        csv_url,espn_url=source_urls("de.1",day)
        from open_matchday_coverage import url
        def reader(u):
            if u==csv_url:return b"Date,HomeTeam,AwayTeam,FTHG,FTAG\n27/11/26,A,B,2,1\n"
            if u==espn_url:return b'{"events":[]}'
            if u==url("de.1",day):return b"date,home,away,ft_home,ft_away,source\n2026-11-27,A,B,2,1,espn\n"
            raise AssertionError(u)
        report=build_report({"a":row},now,reader)
        self.assertEqual(report["groups"][0]["errors"],[],report)
        r=report["groups"][0]["rows"][0]
        self.assertEqual(r["openMatchday"],[2,1])
        self.assertFalse(r["openMatchdayIndependent"])
        self.assertEqual(r["status"],"incomplete")
        self.assertEqual(r["evidenceCount"],1)
        self.assertEqual(r["evidenceReason"],"single_independent_score")
        self.assertEqual(verified_rows(report,now),[])
        def missing(u):
            if u==url("de.1",day):raise OSError("unavailable")
            return reader(u)
        report=build_report({"a":row},now,missing)
        self.assertEqual(report["groups"][0]["openMatchdayErrors"],["OSError"])
        self.assertEqual(verified_rows(report,now),[])

    def test_combined_archive_coverage(self):
        p=dict(date="2026-11-25",league="tr.1",home="A",away="B",result=None)
        f=dict(date=p["date"],league="Türkiye Süper Lig",match="A – B",result=[2,1])
        a={"a":p}
        b={"a":f,"b":dict(f,match="C – D",result=None)}
        combined,counts=combined_archive(a,b)
        self.assertEqual(counts,{"shared":1,"performanceOnly":1})
        self.assertEqual(len(combined),2)
        self.assertEqual(combined[("tr.1",p["date"],"A","B")]["result"],[2,1])
        self.assertIsNone(p["result"])
        conflicting,counts=combined_archive({"a":dict(p,result=[1,0])},b)
        self.assertEqual(counts["conflictingIdentities"],1)
        self.assertEqual(len(conflicting),3)
        now=datetime(2026,11,26,17,tzinfo=TR)
        report=build_report(conflicting,now,lambda url: b"Date,HomeTeam,AwayTeam,FTHG,FTAG\n25/11/26,A,B,2,1\n" if url.endswith(".csv") else b'{"events":[]}')
        self.assertEqual(sum(r["status"]=="ambiguous" for g in report["groups"] for r in g["rows"]),2)
        self.assertEqual(verified_rows(report,now),[])
    def test_cross_archive_aliases(self):
        now=datetime(2026,11,29,17,tzinfo=TR)
        day="2026-11-28"
        p=dict(date=day,league="en.1",home="Manchester City FC",away="Arsenal FC",recordedAt="2026-11-27T17:00:00+03:00",result=None)
        f=dict(date=day,league="İngiltere Premier Lig",match="Man City – Arsenal",recordedAt=p["recordedAt"],result=None)
        combined,counts=combined_archive({"p":p},{"f":f})
        self.assertEqual(counts,{"shared":1})
        event={"date":"2026-11-28T18:00:00Z","competitions":[{"status":{"type":{"completed":True,"name":"STATUS_FULL_TIME"}},"competitors":[{"homeAway":"home","team":{"displayName":"Manchester City"},"score":"2"},{"homeAway":"away","team":{"displayName":"Arsenal"},"score":"1"}]}]}
        def reader(u):
            if u==source_urls("en.1",day)[0]:return b"Date,HomeTeam,AwayTeam,FTHG,FTAG\n28/11/26,Man City,Arsenal,2,1\n"
            if u==source_urls("en.1",day)[1]:return json.dumps({"events":[event]}).encode()
            return b"date,home,away,ft_home,ft_away,source\n"
        verified=verified_rows(build_report(combined,now,reader),now)
        self.assertEqual(len(verified),1)
        self.assertEqual(settle_verified({"p":p},verified,now),1)
        self.assertEqual(settle_verified({"f":f},verified,now,{"İngiltere Premier Lig":"en.1"}),1)
        self.assertEqual(f["result"],[2,1])
        duplicate=dict(p,result=None,home="Man City",away="Arsenal")
        self.assertEqual(settle_verified({"p":p,"duplicate":duplicate},verified,now),0)
        self.assertIsNone(duplicate["result"])
        conflict=dict(verified[0],home="Man City",away="Arsenal",result=[0,0])
        self.assertEqual(settle_verified({"d":duplicate},verified+[conflict],now),0)
        self.assertIsNone(duplicate["result"])
    def test_retry_window(self):
        now=datetime(2026,11,26,17,tzinfo=TR)
        self.assertEqual(RETRY_DAYS,30)
        self.assertTrue(within_window("2026-10-27",now))
        self.assertFalse(within_window("2026-10-26",now))
        self.assertFalse(within_window("2026-11-26",now))
        row=dict(date="2026-11-05",league="de.1",home="A",away="B",result=None)
        report=build_report({"a":row},now,lambda url: b"Date,HomeTeam,AwayTeam,FTHG,FTAG\n05/11/26,A,B,2,1\n" if url.endswith(".csv") else b'{"events":[]}')
        self.assertEqual(len(report["groups"]),1)
        self.assertEqual(verified_rows(report,now),[])
    def test_today_observation_never_settles(self):
        now=datetime(2026,11,27,23,50,tzinfo=TR)
        d="2026-11-27"
        row=dict(date=d,home="A",away="B",league="de.1",recordedAt="2026-11-26T17:00:00+03:00",candidate=.6,result=None)
        event={"date":"2026-11-27T18:00:00Z","competitions":[{"status":{"type":{"completed":True,"name":"STATUS_FULL_TIME"}},"competitors":[{"homeAway":"home","team":{"displayName":"A"},"score":"2"},{"homeAway":"away","team":{"displayName":"B"},"score":"1"}]}]}
        def reader(url):
            if url==source_urls("de.1",d)[0]:return b"Date,HomeTeam,AwayTeam,FTHG,FTAG\n27/11/26,A,B,2,1\n"
            return json.dumps({"events":[event]}).encode()
        report=build_report({"a":row},now,reader)
        self.assertEqual(report["groups"],[])
        self.assertEqual(report["todayObservations"][0]["rows"][0]["status"],"corroborated")
        self.assertEqual(verified_rows(report,now),[])
        same=verified_rows(report,now,include_today=True)
        self.assertEqual(len(same),1)
        self.assertEqual(same[0]["sameDayFinalObservedAt"],now.isoformat())
        self.assertEqual(settle_verified({"a":row},same,now,allow_today=True),0)
        self.assertEqual(verified_rows(report,now+timedelta(minutes=20)),[])
        self.assertEqual(verified_rows(report,now+timedelta(minutes=20),include_today=True),[])
        report["todayObservations"][0]["rows"][0]["espn"]=None
        self.assertEqual(verified_rows(report,now,include_today=True),[])
        self.assertIsNone(row["result"])
        next_report=build_report({"a":row},now+timedelta(minutes=20),reader)
        self.assertEqual(len(verified_rows(next_report,now+timedelta(minutes=20))),1)
    def test_open_matchday_cache_is_date_scoped(self):
        now=datetime(2026,11,29,17,tzinfo=TR)
        days=("2026-11-27","2026-11-28")
        archive={d:dict(date=d,home="A",away="B",league="fr.1",result=None) for d in days}
        requests=[]
        def reader(u):
            if "open-matchday" in u:
                requests.append(u)
                return b"date,home,away,ft_home,ft_away,source\n2026-11-27,A,B,2,1,soccerway\n2026-11-28,A,B,0,3,soccerway\n"
            if u.endswith(".csv"):
                return b"Date,HomeTeam,AwayTeam,FTHG,FTAG\n27/11/26,A,B,2,1\n28/11/26,A,B,0,3\n"
            return b'{"events":[]}'
        report=build_report(archive,now,reader)
        self.assertEqual(len(requests),1)
        self.assertEqual([g["rows"][0]["openMatchday"] for g in report["groups"]],[[2,1],[0,3]])
        rows=verified_rows(report,now)
        self.assertEqual(len(rows),2)
        for row in rows:
            self.assertEqual(len(row["sources"]),2)
            self.assertFalse(any("espn.com" in u for u in row["sources"]))
        report["groups"][0]["rows"][0]["espn"]=[9,9]
        self.assertEqual(len(verified_rows(report,now)),1)

    def test_direct_provider_supersedes_stale_mirror(self):
        from multi_league_results import observed_sources,openligadb_url,open_matchday_url
        day="2026-12-13"
        code="de.1"
        group=dict(league=code,date=day,sources=list(source_urls(code,day)),
                   openLigaDBSource=openligadb_url(code,day),openMatchdaySource=open_matchday_url(code,day))
        row=dict(csv=None,espn=[3,1],openLigaDB=[3,1],openMatchday=[1,1],
                 openMatchdayProvider="openligadb",openMatchdayIndependent=True)
        pairs=observed_sources(group,row)
        self.assertEqual(len(pairs),2)
        self.assertEqual({tuple(score) for _,score in pairs},{(3,1)})
        row["espn"]=[0,0]
        self.assertEqual(len({tuple(score) for _,score in observed_sources(group,row)}),2)

    def test_stale_mirror_report_preserves_archive_and_real_conflicts(self):
        from unittest.mock import patch
        now=datetime(2026,12,14,17,tzinfo=TR)
        day="2026-12-13"
        row=dict(date=day,home="A",away="B",league="de.1",result=[3,1])
        def reader(u): return b"{}"
        def scores(score):
            return lambda raw,day,identify: {identify(day,"A","B"):score}
        def mirror(raw,day,identify):
            return {identify(day,"A","B"):dict(score=[1,1],provider="openligadb",independentOfEspn=True)}
        with patch("multi_league_results.csv_results",return_value={}), patch("multi_league_results.espn_results",side_effect=scores([3,1])), patch("multi_league_results.open_matchday_parse",side_effect=mirror), patch("multi_league_results.openligadb_results",side_effect=scores([3,1])):
            report=build_report({"a":row},now,reader)
            observed=report["groups"][0]["rows"][0]
            self.assertEqual(observed["status"],"corroborated")
            self.assertTrue(observed["openMatchdayMirrorSuperseded"])
            self.assertEqual(observed["openMatchday"],[1,1])
            self.assertEqual(len(verified_rows(report,now)),1)
        with patch("multi_league_results.csv_results",return_value={}), patch("multi_league_results.espn_results",side_effect=scores([0,0])), patch("multi_league_results.open_matchday_parse",side_effect=mirror), patch("multi_league_results.openligadb_results",side_effect=scores([3,1])):
            report=build_report({"a":row},now,reader)
            self.assertEqual(report["groups"][0]["rows"][0]["status"],"conflict")
            self.assertEqual(verified_rows(report,now),[])

if __name__=="__main__": unittest.main()

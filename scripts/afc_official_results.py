"""Read-only official J.League AFC Elite result adapter; not yet a settlement source."""
import re
from datetime import datetime,timezone,timedelta
from html.parser import HTMLParser

URL="https://www.jleague.jp/en/acle/match/search-list/"
JST=timezone(timedelta(hours=9))
# Explicit reviewed source spellings and short labels; no fuzzy name matching.
NAMES={
    "Beijing Guoan":("Beijing FC","BeijingFC"),
    "Ratchaburi FC":("Ratchaburi FC","Ratchaburi"),
    "Johor Darul Ta'zim":("Johor Darul Ta'zim FC","JDT"),
    "Daejeon Hana Citizen FC":("Daejeon Hana Citizen","Daejeon"),
    "Buriram United":("Buriram United","Buriram"),
    "Kyoto Sanga":("Kyoto Sanga F.C.","KSF"),
}
HEADER=re.compile(r"\b(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun),\s+(\d{1,2}\s+[A-Z][a-z]{2}\s+\d{4})\s*\(JST\)")
class Visible(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=[];self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style","template"):self.skip+=1
    def handle_endtag(self,tag):
        if tag in ("script","style","template") and self.skip:self.skip-=1
    def handle_data(self,data):
        if not self.skip and data.strip():self.parts.append(data.strip())
def text(raw):
    parser=Visible();parser.feed(raw.decode("utf-8-sig"))
    return re.sub(r"\s+"," "," ".join(parser.parts)).strip()
def sections(raw):
    body=text(raw);heads=list(HEADER.finditer(body));out={}
    for i,h in enumerate(heads):
        day=datetime.strptime(h.group(1),"%d %b %Y").date().isoformat()
        block=body[h.end():heads[i+1].start() if i+1<len(heads) else len(body)]
        if day in out:out[day]=None
        else:out[day]=block if "League Stage Matchday" in block else None
    return out
def team(name):
    long,short=NAMES[name]
    return re.escape(long)+r"(?:\s*"+re.escape(short)+r")?"
def find_result(blocks,r):
    if r.get("league")!="afc.champions" or r.get("home") not in NAMES or r.get("away") not in NAMES:
        return {"status":"unsupported_identity"}
    kickoff=datetime.fromisoformat(r["kickoff"]).astimezone(JST)
    block=blocks.get(kickoff.date().isoformat())
    if not block:return {"status":"date_or_stage_missing"}
    # Require exact teams, orientation, JST kickoff (allow one-minute displayed kickoff delay),
    # explicit Full Time and numeric score. Never interpret live or upcoming rows as final.
    kickoff_labels={kickoff.strftime("%H:%M"),(kickoff+timedelta(minutes=1)).strftime("%H:%M")}
    time=r"(?:"+"|".join(re.escape(x) for x in sorted(kickoff_labels))+r")"
    pattern=r"(?<!\d)"+time+r"\s+KO\s+"+team(r["home"])+r"\s+(\d{1,2})\s+Full Time\s+(\d{1,2})\s+"+team(r["away"])+r"(?=\s|$)"
    hits=list(re.finditer(pattern,block))
    if len(hits)!=1:return {"status":"ambiguous" if hits else "no_explicit_final"}
    score=list(map(int,hits[0].groups()))
    if any(v<r["score"][i] for i,v in enumerate(score)):return {"status":"score_conflict"}
    return {"status":"official_source_final","observedScore":score}

def audit(records,coverage,now,reader):
    eligible={k:r for k,r in records.items() if r.get("league")=="afc.champions" and timedelta(minutes=105)<=now-datetime.fromisoformat(r["kickoff"])<=timedelta(days=14)}
    if not eligible:return {"status":"no_due_afc_records","rows":{}}
    try:blocks=sections(reader(URL))
    except (OSError,ValueError,TypeError,UnicodeError):return {"status":"source_unavailable","rows":{}}
    rows={}
    for key,r in list(sorted(eligible.items()))[:48]:
        result=find_result(blocks,r)
        espn=coverage.get("observations",{}).get(key,{})
        match=result["status"]=="official_source_final" and espn.get("status")=="single_source_final"
        rows[key]=dict(result,source=URL,checkedAt=now.isoformat(),comparison=("agree" if result["observedScore"]==espn["observedScore"] else "conflict") if match else "awaiting_both_sources",usedForSettlement=False)
    return {"status":"observed_only","rows":rows,"source":URL,"dateSections":len(blocks)}

def historical_comparison(reader):
    """Actual completed fixtures; never write historical trials into the forecast ledger."""
    import json
    from scoreboard_snapshot import parse
    day="2026-11-24"
    espn_url="https://site.api.espn.com/apis/site/v2/sports/soccer/afc.champions/scoreboard?dates=20261124"
    blocks=sections(reader(URL))
    rows,invalid=parse(json.loads(reader(espn_url)),day)
    fixtures=[("Daejeon Hana Citizen FC","Beijing Guoan"),("Ratchaburi FC","Johor Darul Ta'zim")]
    checks=[]
    for home,away in fixtures:
        matches=[r for r in rows if r["home"]==home and r["away"]==away and r["state"]=="post" and r["status"]=="STATUS_FULL_TIME" and r["score"] is not None]
        if len(matches)!=1:
            checks.append(dict(home=home,away=away,status="espn_missing_or_ambiguous"))
            continue
        row=matches[0]
        official=find_result(blocks,dict(row,league="afc.champions",score=[0,0]))
        checks.append(dict(home=home,away=away,espnScore=row["score"],official=official,status=("agree" if official["observedScore"]==row["score"] else "conflict") if official["status"]=="official_source_final" else "official_missing"))
    return dict(mode="historical_source_comparison_only",sources=[espn_url,URL],invalidEspnRows=invalid,checks=checks,agree=sum(r["status"]=="agree" for r in checks),usedForSettlement=False)

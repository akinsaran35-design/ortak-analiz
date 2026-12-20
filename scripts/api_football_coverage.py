"""Private opt-in coverage probe. No production publishing or predictions."""
import json
import os
from urllib.request import Request, urlopen

def summarize(payload):
    errors = payload.get("errors")
    if errors:
        allowed = {"token", "requests", "rateLimit", "plan", "subscription", "access", "current", "season", "key", "endpoint", "ip"}
        categories = sorted(set(errors) & allowed) if isinstance(errors, dict) else []
        raise ValueError("Provider error categories: " + (", ".join(categories) or "unclassified"))
    if not isinstance(payload.get("response"), list):
        raise ValueError("Invalid response schema")
    rows = []
    for item in payload["response"]:
        for season in item.get("seasons", []):
            if season.get("current") is not True:
                continue
            c = season.get("coverage") or {}
            f = c.get("fixtures") or {}
            rows.append(dict(id=item["league"]["id"], name=item["league"]["name"],
                             country=item["country"]["name"], season=season["year"],
                             events=f.get("events") is True,
                             statistics=f.get("statistics_fixtures") is True,
                             lineups=f.get("lineups") is True,
                             odds=c.get("odds") is True))
    return {"researchOnly": True, "commercialRightsVerified": False,
            "leagueSeasons": len(rows), "statistics": sum(r["statistics"] for r in rows),
            "odds": sum(r["odds"] for r in rows), "rows": rows}

def main():
    key = os.environ.get("API_FOOTBALL_KEY")
    if not key:
        raise SystemExit("API_FOOTBALL_KEY is required; no request made")
    request = Request("https://v3.football.api-sports.io/status",
                      headers={"x-apisports-key": key})
    with urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if payload.get("errors"):
        summarize(payload)
    status = payload.get("response")
    if not isinstance(status, dict):
        raise ValueError("Invalid status response")
    subscription = status.get("subscription", {})
    requests = status.get("requests", {})
    result = {"active": subscription.get("active") is True,
              "dailyLimit": int(requests.get("limit_day", 0)),
              "used": int(requests.get("current", 0))}
    # Only aggregate counts are printed; no provider rows are published.
    print(json.dumps({k:v for k,v in result.items() if k != "rows"}))

if __name__ == "__main__":
    main()

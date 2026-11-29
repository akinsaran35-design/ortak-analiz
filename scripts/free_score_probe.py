"""Read-only connectivity probe. Never settle forecasts from this diagnostic."""
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

SOURCES = {
    "sportscore": "https://sportscore.com/api/widget/matches/?sport=football&limit=10",
    "thesportsdb": "https://www.thesportsdb.com/api/v1/json/123/eventsday.php?d=2026-11-28&s=Soccer",
    "openligadb": "https://api.openligadb.de/getmatchdata/bl1/2026",
}
def probe(name, url):
    result = {"provider": name, "url": url}
    try:
        with urlopen(Request(url, headers={"User-Agent": "OrtakAnaliz/1.0 free-score-probe", "Accept": "application/json"}), timeout=12) as response:
            data = response.read(1500000)
            result["httpStatus"] = response.status
            payload = json.loads(data)
            result["validJson"] = isinstance(payload, (dict, list))
            result["rootKeys"] = list(payload)[:12] if isinstance(payload, dict) else ["list"]
            if name == "sportscore":
                result["returnedMatches"] = len(payload.get("matches", [])) if isinstance(payload, dict) and isinstance(payload.get("matches"), list) else None
            elif name == "thesportsdb":
                result["returnedEvents"] = len(payload.get("events") or []) if isinstance(payload, dict) else None
            elif name == "openligadb":
                result["returnedMatches"] = len(payload) if isinstance(payload, list) else None
    except (HTTPError, URLError, OSError, ValueError, TimeoutError) as exc:
        result["error"] = type(exc).__name__
        if isinstance(exc, HTTPError): result["httpStatus"] = exc.code
    return result

if __name__ == "__main__":
    report = {"updatedAt": datetime.now(timezone.utc).isoformat(), "mode": "read_only", "sources": [probe(n, u) for n, u in SOURCES.items()]}
    Path("free_score_probe.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))

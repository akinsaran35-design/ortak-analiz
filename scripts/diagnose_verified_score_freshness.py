"""Read-only diagnostic; historical replay is not settlement authorization."""
import json
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from verified_results import load_verified, canonical_id

def main():
    now = datetime.now(ZoneInfo("Europe/Istanbul"))
    root = Path(".")
    def identities(rows):
        return {canonical_id(r["date"], r["league"], r["home"], r["away"])
                for r in rows}
    current = identities(load_verified(root, now))
    print("Current verified identities:", len(current))
    for name in ("results_source_pilot.json", "multi_league_results.json"):
        path = root / name
        if not path.exists():
            print(name, "missing")
            continue
        stamp = datetime.fromisoformat(json.loads(path.read_text())["updatedAt"])
        age = now - stamp
        print(name, "age minutes:", round(age.total_seconds()/60, 2),
              "fresh:", timedelta(0) <= age <= timedelta(minutes=30))
        historical = identities(load_verified(root, stamp))
        print("Historical replay identities:", len(historical),
              "not currently available:", len(historical-current))
    print("Diagnostic only; no results or forecasts written.")

if __name__ == "__main__":
    main()

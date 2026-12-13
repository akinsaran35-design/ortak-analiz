"""Opt-in source inventory; no forecasts, prices, or public data publication."""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen, HTTPRedirectHandler, build_opener
from urllib.parse import urlencode
from urllib.error import HTTPError

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def read_json(req):
    with build_opener(NoRedirect()).open(req, timeout=20) as response:
        data = response.read(2_000_001)
        if len(data) > 2_000_000:
            raise ValueError("response_size")
        return json.loads(data)

def clone_identity_audit(data):
    """Resolve only explicit catalogue links; never infer country or independence."""
    names = {}
    by_slug = {}
    for row in data:
        slug = row["slug"].strip().casefold()
        by_slug[slug] = row
        names.setdefault(row["bookmakerName"].strip().casefold(), set()).add(slug)
    counts = dict(explicitNoClone=0, resolvedClone=0, missingCloneMetadata=0,
                  unresolvedCloneTarget=0, ambiguousCloneTarget=0, cyclicClone=0)
    roots = set()
    for slug in by_slug:
        current = slug
        visited = set()
        while True:
            if current in visited:
                counts["cyclicClone"] += 1
                break
            visited.add(current)
            row = by_slug[current]
            if "cloneOf" not in row:
                counts["missingCloneMetadata"] += 1
                break
            target = row["cloneOf"]
            if target is None:
                counts["explicitNoClone" if current == slug else "resolvedClone"] += 1
                roots.add(current)
                break
            matches = names.get(target.strip().casefold(), set())
            if not matches:
                counts["unresolvedCloneTarget"] += 1
                break
            if len(matches) != 1:
                counts["ambiguousCloneTarget"] += 1
                break
            current = next(iter(matches))
    return dict(counts, catalogueRootGroups=len(roots),
                independentlyVerifiedCompanies=None, verifiedOriginCountries=None,
                originCountryVerified=False, rawIdentityPublished=False)

def odds_papi_catalog(data):
    if not isinstance(data, list):
        raise ValueError("invalid_catalog")
    seen, clones, live, unknown = set(), 0, 0, 0
    for row in data:
        if not isinstance(row, dict):
            raise ValueError("invalid_row")
        slug, name = row.get("slug"), row.get("bookmakerName")
        flag, clone = row.get("liveOdds"), row.get("cloneOf")
        if not isinstance(slug, str) or not slug.strip() or not isinstance(name, str) or not name.strip():
            raise ValueError("invalid_identity")
        if slug.strip().casefold() in seen or (flag is not None and type(flag) is not bool):
            raise ValueError("duplicate_or_invalid_flag")
        if clone is not None and (not isinstance(clone, str) or not clone.strip()):
            raise ValueError("invalid_clone")
        seen.add(slug.strip().casefold())
        clones += clone is not None
        live += flag is True
        unknown += flag is None
    return {"catalogEntries": len(seen), "declaredCloneEntries": clones,
            "liveFlagTrue": live, "liveFlagUnknown": unknown,
            "bookmakerCountryCoverage": None, "accountEntitlementsVerified": False,
            "identityAudit": clone_identity_audit(data)}

def oddfeeds_catalog(data):
    if not isinstance(data, dict) or data.get("status") != "ok" or not isinstance(data.get("data"), list):
        raise ValueError("invalid_catalog")
    ids, names, count = set(), set(), 0
    for row in data["data"]:
        if not isinstance(row, dict):
            raise ValueError("invalid_row")
        ident, name = row.get("id"), row.get("name")
        pre, live = row.get("prematch_leagues_cnt"), row.get("inplay_leagues_cnt")
        if type(ident) is not int or ident <= 0 or not isinstance(name, str) or not name.strip():
            raise ValueError("invalid_identity")
        if ident in ids or name.strip().casefold() in names or any(type(v) is not int or v < 0 for v in (pre, live)):
            raise ValueError("duplicate_or_invalid_count")
        ids.add(ident)
        names.add(name.strip().casefold())
        count += pre > 0
    return {"fixtureCountryEntries": len(ids), "fixtureCountriesWithPrematchLeagues": count,
            "bookmakerCountryCoverage": None, "accountEntitlementsVerified": False}

def probe(provider, key, reader=read_json):
    if not key:
        return {"status": "missing_key", "metrics": None}
    try:
        if provider == "OddsPapi":
            req = Request("https://api.oddspapi.io/v4/bookmakers?" + urlencode({"apiKey": key}),
                          headers={"Accept": "application/json"})
            parse = odds_papi_catalog
        elif provider == "OddFeeds":
            req = Request("https://oddfeeds.com/api/v1/feeds",
                          data=json.dumps({"prematch": True, "inplay": False}).encode(),
                          headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                                   "Accept": "application/json"}, method="POST")
            parse = oddfeeds_catalog
        else:
            raise ValueError("unknown_provider")
        metrics = parse(reader(req))
        return {"status": "catalog_received", "metrics": metrics}
    except HTTPError as exc:
        return {"status": "http_" + str(exc.code), "metrics": None}
    except (ValueError, TypeError, KeyError):
        return {"status": "invalid_response", "metrics": None}
    except Exception:
        return {"status": "connection_error", "metrics": None}

def combined_status(providers):
    """Combine access evidence, never add incompatible coverage counts."""
    received = [name for name, row in providers.items() if row["status"] == "catalog_received"]
    nonempty = []
    for name in received:
        metrics = providers[name]["metrics"]
        field = "catalogEntries" if name == "OddsPapi" else "fixtureCountriesWithPrematchLeagues"
        if metrics[field] > 0:
            nonempty.append(name)
    mode = ("dual_catalog" if len(nonempty) == 2 else
            "single_catalog" if len(nonempty) == 1 else "no_usable_catalog")
    return {"status": mode, "catalogResponses": received, "nonemptyCatalogs": nonempty,
            "fallbackCatalogAvailable": len(nonempty) == 1,
            "uniqueBookmakers": None, "verifiedForeignBookmakers": None,
            "overlapCount": None, "combinedOddsAvailable": False,
            "oddsFallbackVerified": False,
            "reason": "catalog_only_no_verified_cross_provider_identity"}

def run(enabled=False, environ=None, reader=read_json, guarded=False):
    env = os.environ if environ is None else environ
    providers = {}
    account = None
    if enabled and guarded:
        from global_odds_account_guard import check_account
        account = check_account(env.get("ODDSPAPI_API_KEY", "").strip(), reader)
    for name, var in (("OddsPapi", "ODDSPAPI_API_KEY"), ("OddFeeds", "ODDFEEDS_API_KEY")):
        if name == "OddsPapi" and account is not None and not account["catalogAllowed"]:
            providers[name] = {"status": "account_guard_blocked", "metrics": None}
            continue
        providers[name] = (probe(name, env.get(var, "").strip(), reader) if enabled
                           else {"status": "disabled", "metrics": None})
    return {"updatedAt": datetime.now(timezone.utc).isoformat(), "mode": "research_only",
            "scope": "all_catalog_entries_no_country_allowlist", "providers": providers,
            "combined": combined_status(providers),
            "oddsPapiAccountCheck": account,
            "oddsCollectionVerified": False, "productionEnabled": False,
            "redistributionRightsVerified": False}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", action="store_true", help="Explicit opt-in: at most one request per configured provider")
    parser.add_argument("--guarded", action="store_true", help="Check account quota before OddsPapi catalog request")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(run(args.probe, guarded=args.guarded), indent=2), encoding="utf-8")

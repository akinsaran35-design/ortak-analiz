"""Embed schedule-only fallback and verify actual deployed fixture bytes."""
import argparse
import json
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError

ID = "independent-fixtures-fallback"
FORECAST_FILE = "expanded_current_preview.json"

def validate_forecast(report, schedule_updated_at, now=None):
    now = now or datetime.now(timezone.utc)
    if (report.get("version") != "1"
        or report.get("mode") != "expanded_current_forecast_research"
        or report.get("source") != "ESPN"
        or report.get("historySource") != "ESPN"
        or report.get("fixturesUpdatedAt") != schedule_updated_at
        or report.get("scoresIndependentlyCorroborated") is not False
        or report.get("modelCalibrated") is not False
        or report.get("productionEnabled") is not False
        or report.get("bettingRecommendation") is not False
        or not isinstance(report.get("rows"), list)):
        raise ValueError("invalid experimental forecast report")
    stamp = datetime.fromisoformat(report["updatedAt"].replace("Z", "+00:00"))
    if stamp.tzinfo is None or not 0 <= (now-stamp).total_seconds() < 7200:
        raise ValueError("invalid experimental forecast timestamp")
    return report

def validate(report, now=None):
    now = now or datetime.now(timezone.utc)
    if (report.get("version") != "1" or report.get("source") != "ESPN"
        or report.get("predictionsEnabled") is not False
        or report.get("usedForSettlement") is not False
        or not isinstance(report.get("rows"), list)):
        raise ValueError("invalid schedule-only report")
    stamp = datetime.fromisoformat(report["updatedAt"].replace("Z", "+00:00"))
    if stamp.tzinfo is None or not 0 <= (now-stamp).total_seconds() < 7200:
        raise ValueError("invalid fixture timestamp")
    if "expandedCurrentForecastPreview" in report:
        validate_forecast(report["expandedCurrentForecastPreview"], report["updatedAt"], now)
    return report

def publish_forecast(site, schedule):
    path = site / FORECAST_FILE
    preview = schedule.get("expandedCurrentForecastPreview")
    if preview is None:
        path.unlink(missing_ok=True)
        return
    validate_forecast(preview, schedule["updatedAt"])
    path.write_text(json.dumps(preview, ensure_ascii=True, allow_nan=False) + "\n", encoding="utf-8")

def embed(html, report):
    validate(report)
    if ID in html:
        raise ValueError("duplicate fixture fallback")
    payload = json.dumps(report, ensure_ascii=True, allow_nan=False).replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    marker = '<script src="./money-v497.js'
    if html.count(marker) != 1:
        raise ValueError("missing application script marker")
    return html.replace(marker, f'<script type="application/json" id="{ID}">{payload}</script>\n'+marker, 1)

class EmbeddedReport(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.active = False
        self.count = 0
        self.parts = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "script" and a.get("id") == ID and a.get("type") == "application/json":
            self.active = True
            self.count += 1
    def handle_endtag(self, tag):
        if tag == "script":
            self.active = False
    def handle_data(self, data):
        if self.active:
            self.parts.append(data)

def extract(html):
    parser = EmbeddedReport()
    parser.feed(html)
    if parser.count != 1:
        raise ValueError("missing or duplicate embedded report")
    return json.loads("".join(parser.parts))

def verify(site, base):
    expected = validate(json.loads((site/"independent_fixtures.json").read_text(encoding="utf-8")))
    if not base.startswith("https://"):
        raise ValueError("invalid public HTTPS URL")
    base = base.rstrip("/") + "/"
    for attempt in range(10):
        try:
            def read(name):
                url = base + name + "?fixture_verify=" + str(time.time_ns())
                with urlopen(Request(url, headers={"Cache-Control":"no-cache","User-Agent":"OrtakAnaliz-Fixture-Verification"}), timeout=10) as response:
                    return response.read().decode("utf-8")
            actual = validate(json.loads(read("independent_fixtures.json")))
            embedded = validate(extract(read("index.html")))
            if actual != expected or embedded != expected:
                raise ValueError("published fixture content differs from staged report")
            print("Public fixture JSON and HTML fallback verified:", len(actual["rows"]), "rows")
            return
        except (OSError, URLError, ValueError, KeyError, TypeError) as exc:
            print("Public verification attempt", attempt+1, type(exc).__name__, str(exc))
            if attempt < 9:
                time.sleep(5)
    raise SystemExit("Public fixture delivery not verified")

def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["embed","verify"])
    p.add_argument("site", type=Path)
    p.add_argument("url", nargs="?")
    a = p.parse_args()
    if a.command == "embed":
        report = json.loads((a.site/"independent_fixtures.json").read_text(encoding="utf-8"))
        validate(report)
        publish_forecast(a.site, report)
        index = a.site/"index.html"
        index.write_text(embed(index.read_text(encoding="utf-8"), report), encoding="utf-8")
    else:
        verify(a.site, a.url or "")

if __name__ == "__main__":
    main()

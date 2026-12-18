const assert = require("node:assert/strict");
const { chromium } = require("playwright");

(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 393, height: 852 } });
    const page = await context.newPage();
    const now = Date.parse("2026-12-18T12:00:00+03:00");
    await page.clock.install({ time: new Date(now) });

    const updatedAt = new Date(now).toISOString();
    const record = {
      date: "2026-12-18",
      league: "Almanya Bundesliga",
      match: "Archive Test Home – Archive Test Away",
      recordedAt: "2026-12-16T12:00:00+03:00",
      kickoff: "2026-12-18T11:00:00+03:00",
      result: [2, 0],
      resultSources: ["https://scores.example/a", "https://results.example/b"],
      markets: { "1.5 Üst": 75, "2.5 Üst": 48, "KG Var": 51 },
    };
    const report = {
      mode: "research_only",
      productionApproved: false,
      updatedAt,
      byMarket: {
        "1.5 Üst": { recorded: 1, settled: 1, won: 1, lost: 0, pending: 0 },
      },
    };
    const data = {
      daily: { updatedAt, upcoming: [], candidates: [], leaguesLoaded: 9 },
      prediction_archive: { "archived-fixture": record },
      daily_virtual_coupon_performance: report,
      snapshot_integrity: { status: "PASS", errors: [], updatedAt, reportTimestamps: {} },
    };

    await page.route(/\.json(?:\?|$)/, route => {
      const name = new URL(route.request().url()).pathname.split("/").pop().replace(/\.json$/, "");
      return data[name]
        ? route.fulfill({ status: 200, json: data[name] })
        : route.fulfill({ status: 404, body: "missing" });
    });

    await page.goto("http://127.0.0.1:8765/index.html");
    const match = page.locator(".match-card").filter({ hasText: "Archive Test Home" });
    await match.getByText("Bitti · 2 – 0", { exact: true }).waitFor();
    await match.getByText("✓ Gerçekleşti", { exact: true }).waitFor();

    await page.locator("#tab-coupons").click();
    await page.locator('[data-coupon-view="history"]').click();
    const history = page.locator("#coupon-history");
    await history.getByRole("heading", { name: "Günlük sanal kupon başarısı" }).waitFor();
    await history.getByRole("heading", { name: "1.5 Üst", exact: true }).waitFor();
    await history.getByText("Tutan", { exact: true }).waitFor();

    console.log("Archived verified score and settled coupon success rendered.");
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});

const assert = require("node:assert/strict");
const { expandedForecastForFixture } = require("../mobile-v487.js");

const now = Date.parse("2026-12-18T12:00:00+03:00");
const schedule = { updatedAt: "2026-12-18T12:00:00+03:00" };
const fixture = {
  code: "ksa.1",
  eventId: "12345",
  homeId: "100",
  awayId: "200",
  home: "Home",
  away: "Away",
  kickoff: "2026-12-19T18:00:00+03:00",
};
const market = {
  "1.5 Üst": 70,
  "2.5 Üst": 50,
  "2.5 Alt": 50,
  "KG Var": 55,
  "KG Yok": 45,
};
const forecast = {
  historySource: "ESPN",
  identitySource: "ESPN numeric team IDs",
  scoresIndependentlyCorroborated: false,
  modelCalibrated: false,
  productionEnabled: false,
  bettingRecommendation: false,
  poisson: market,
  dixonColes: market,
  expectedGoals: [1.5, 1.1],
  sample: { home: 6, away: 5 },
  trainingMatches: 24,
  trainingThrough: "2026-12-17",
  dixonColesRhoFitted: true,
};
const report = {
  version: "1",
  mode: "expanded_current_forecast_research",
  source: "ESPN",
  historySource: "ESPN",
  updatedAt: "2026-12-18T12:00:00+03:00",
  fixturesUpdatedAt: schedule.updatedAt,
  scoresIndependentlyCorroborated: false,
  modelCalibrated: false,
  productionEnabled: false,
  bettingRecommendation: false,
  rows: [{
    ...fixture,
    date: "2026-12-19",
    historyCutoffExclusive: "2026-12-18",
    status: "forecast",
    forecast,
  }],
};

assert.deepEqual(expandedForecastForFixture(report, fixture, schedule, now), {
  poisson: market,
  dixonColes: market,
  sample: { home: 6, away: 5 },
  trainingMatches: 24,
  trainingThrough: "2026-12-17",
  rhoFitted: true,
});
assert.deepEqual(expandedForecastForFixture(null, fixture, {
  ...schedule,
  expandedCurrentForecastPreview: report,
}, now), {
  poisson: market,
  dixonColes: market,
  sample: { home: 6, away: 5 },
  trainingMatches: 24,
  trainingThrough: "2026-12-17",
  rhoFitted: true,
});
assert.equal(expandedForecastForFixture(report, { ...fixture, homeId: "999" }, schedule, now), null);
assert.equal(expandedForecastForFixture({ ...report, productionEnabled: true }, fixture, schedule, now), null);
assert.equal(expandedForecastForFixture({
  ...report,
  updatedAt: "2026-12-18T08:00:00+03:00",
}, fixture, schedule, now), null);
console.log("Expanded forecast UI identity and research-only gates passed.");

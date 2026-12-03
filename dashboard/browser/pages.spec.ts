import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import type { Forecast } from "../src/types/public";

const approved: Forecast[] = JSON.parse(readFileSync("public/data/forecasts.json", "utf8")).data.rows;
const latest = approved[0];

test("saved volatility chart selects windows, filters outcomes and exports the archive", async ({page}, info) => {
  await page.route("**/embed-widget/**", route => route.fulfill({body: "SPY quote", contentType: "text/plain"}));
  await page.goto("./");
  const history = page.getByRole("region", {name: "Forecast history & outcomes"});
  const outcome = page.getByRole("group", {name: "Selected forecast outcome"});
  await expect(history.getByText(new RegExp(`^${approved.length} saved windows`))).toBeVisible();
  await expect(outcome.locator("strong")).toHaveText(latest.outcome ? `${latest.outcome.observed_pct.toFixed(3)}%` :
    latest.outcome_status === "withheld" ? "Withheld" : "Pending");
  await expect(history.locator(".recharts-line-curve")).toHaveCount(4);
  await history.locator(".recharts-line-dots circle").first().click();
  await expect(history.getByLabel("Inspect saved forecast")).toHaveValue(approved.at(-1)!.id);
  await history.getByRole("button", {name: "20-session benchmark", exact: true}).click();
  await expect(history.locator(".recharts-line-curve")).toHaveCount(3);
  const observed = approved.find(row => row.outcome_status === "observed")!;
  await history.getByLabel("Inspect saved forecast").selectOption(observed.id);
  await expect(outcome.getByText(`${observed.outcome!.observed_pct.toFixed(3)}%`, {exact: true})).toBeVisible();
  await expect(page.locator(".ridge dd")).toHaveText(observed.predictions_pct.ridge.toFixed(3) + "%");
  await history.getByLabel("History outcome filter").selectOption("pending");
  const pendingRows = approved.filter(row => row.outcome_status === "pending");
  const latestPending = pendingRows[0];
  await expect(history.locator(".recharts-line-curve")).toHaveCount(pendingRows.length > 1 ? 2 : 0);
  await history.getByText("Data table", {exact: true}).click();
  for (let offset = 0; offset < Math.max(1, pendingRows.length); offset += 12) {
    await expect(history.getByRole("cell", {name: "pending", exact: true}))
      .toHaveCount(Math.min(12, Math.max(0, pendingRows.length - offset)));
    if (offset + 12 < pendingRows.length) await history.getByRole("button", {name: "Next", exact: true}).click();
  }
  if (latestPending) await expect(history.getByRole("cell",
    {name: latestPending.target_sessions.at(-1)!, exact: true}).first()).toBeVisible();
  await history.getByLabel("History outcome filter").selectOption("withheld");
  const withheldRows = approved.filter(row => row.outcome_status === "withheld");
  if (!withheldRows.length) await expect(history.getByText("No saved windows match this outcome status.")).toBeVisible();
  else await expect(history.getByRole("cell", {name: "withheld", exact: true}).first()).toBeVisible();
  await history.getByLabel("History outcome filter").selectOption("all");
  const downloadPromise = page.waitForEvent("download");
  await history.getByRole("button", {name: "Download saved-volatility-forecasts as CSV"}).click();
  const download = await downloadPromise;
  const csv = readFileSync((await download.path())!, "utf8");
  expect(csv.split("\r\n")).toHaveLength(approved.length + 1);
  expect(csv).toContain('"Calculated at (UTC)"');
  expect(csv).toContain('"Input volatility_20 (decimal)"');
  expect(csv).toContain('"Ridge regression signed error (pp)"');
  expect(csv).toContain('"Forecast evidence ID"');
  expect(csv).toContain(latest.id);
  expect(csv).toContain(`\r\n"${latest.origin}",`);
  if (pendingRows.length) expect(csv).toContain('"pending","",""');
  if (withheldRows.length) expect(csv).toContain('"withheld","",""');
  await history.getByLabel("Inspect saved forecast").selectOption(latest.id);
  await page.screenshot({path: info.outputPath("forecast-history-desktop.png"), fullPage: true});
  await page.setViewportSize({width: 375, height: 812});
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
  await page.screenshot({path: info.outputPath("forecast-history-mobile.png"), fullPage: true});
});

test("a later publication adds a saved forecast and reveals an outcome without losing earlier predictions", async ({page}) => {
  const manifest = JSON.parse(readFileSync("public/data/manifest.json", "utf8"));
  const initialManifest = structuredClone(manifest);
  manifest.generated_at = new Date(Date.parse(manifest.generated_at) + 3_600_000).toISOString();
  const files = new Map<string, string>();
  const nextOrigin = latest.target_sessions[0];
  const extraTarget = new Date(latest.target_sessions[4] + "T12:00:00Z");
  do { extraTarget.setUTCDate(extraTarget.getUTCDate() + 1); } while ([0, 6].includes(extraTarget.getUTCDay()));
  const newRecord: Forecast = {...latest, id: "a".repeat(64), origin: nextOrigin,
    target_sessions: [...latest.target_sessions.slice(1), extraTarget.toISOString().slice(0, 10)],
    study: "operational", timing: "operational", calculated_at_utc: undefined,
    next_update_after_utc: latest.target_sessions[1] + "T21:05:00Z",
    issued_at_utc: nextOrigin + "T21:07:00Z", acquired_at_utc: nextOrigin + "T21:06:00Z",
    scheduled_close_utc: nextOrigin + "T21:00:00Z", outcome_status: "pending", outcome: undefined,
    predictions_pct: {...latest.predictions_pct, ridge: 2.345}};
  // Supply a pending operational case explicitly: real archives can have any
  // number of pending windows, including zero after a prolonged interruption.
  const resolved: Forecast = {...latest, study: "operational", timing: "operational",
    calculated_at_utc: undefined, issued_at_utc: latest.issued_at_utc ?? latest.calculated_at_utc,
    next_update_after_utc: latest.next_update_after_utc ?? latest.target_sessions[0] + "T21:05:00Z",
    outcome_status: "pending", outcome: undefined};
  const initialForecasts = JSON.parse(readFileSync("public/data/forecasts.json", "utf8"));
  initialForecasts.data.rows[0] = resolved;
  const initialBody = JSON.stringify(initialForecasts);
  initialManifest.datasets.forecasts.sha256 = createHash("sha256").update(initialBody).digest("hex");
  for (const [key, entry] of Object.entries(manifest.datasets) as [string, {file: string; sha256: string}][]) {
    const doc = JSON.parse(readFileSync("public/data/" + entry.file, "utf8"));
    doc.generated_at = manifest.generated_at;
    if (key === "forecasts") {
      const resolvedIndex = doc.data.rows.findIndex((row: Forecast) => row.id === resolved.id);
      doc.data.rows[resolvedIndex] = {...resolved, outcome_status: "observed", outcome: {
        observed_pct: 0, acquired_at_utc: resolved.target_sessions[4] + "T21:20:00Z",
        signed_error_pp: resolved.predictions_pct, absolute_error_pp: resolved.predictions_pct,
      }};
      doc.data.rows.unshift(newRecord);
    }
    if (key === "status") doc.data.forecast_service = {status: "current", expected_origin: newRecord.origin,
      latest_origin: newRecord.origin, next_update_after_utc: newRecord.next_update_after_utc};
    const body = JSON.stringify(doc);
    files.set(entry.file, body);
    entry.sha256 = createHash("sha256").update(body).digest("hex");
  }
  files.set("manifest.json", JSON.stringify(manifest));
  let updated = false;
  await page.route("**/data/*.json", route => {
    const filename = new URL(route.request().url()).pathname.split("/").pop()!;
    if (updated) return route.fulfill({contentType: "application/json", body: files.get(filename)});
    if (filename === "manifest.json") return route.fulfill({json: initialManifest});
    if (filename === "forecasts.json") return route.fulfill({contentType: "application/json", body: initialBody});
    return route.continue();
  });
  await page.clock.install({time: new Date(newRecord.issued_at_utc!)});
  await page.goto("./");
  const history = page.getByRole("region", {name: "Forecast history & outcomes"});
  await expect(history.getByText(new RegExp(`^${approved.length} saved windows`))).toBeVisible();
  await expect(page.getByRole("group", {name: "Selected forecast outcome"}).getByText("Pending", {exact: true})).toBeVisible();
  updated = true;
  await page.clock.fastForward(61_000);
  await expect(history.getByText(new RegExp(`^${approved.length + 1} saved windows`))).toBeVisible();
  await expect(page.getByRole("heading", {name: "Forecast", exact: true})).toBeVisible();
  await expect(page.locator(".ridge dd")).toHaveText("2.345%");
  await expect(page.getByLabel("Prediction date").locator("option:checked")).toHaveText(newRecord.origin);
  await history.getByLabel("Inspect saved forecast").selectOption(resolved.id);
  await expect(page.getByRole("group", {name: "Selected forecast outcome"}).getByText("0.000%", {exact: true})).toBeVisible();
  await expect(page.locator(".ridge dd")).toHaveText(resolved.predictions_pct.ridge.toFixed(3) + "%");
  const exportDownload = page.waitForEvent("download");
  await history.getByRole("button", {name: "Download saved-volatility-forecasts as CSV"}).click();
  const exported = readFileSync((await (await exportDownload).path())!, "utf8");
  const observedCsvRow = exported.split("\r\n").find(line => line.startsWith(`"${resolved.origin}",`))!;
  expect(observedCsvRow).toContain('"observed","0"');
  expect(observedCsvRow).toContain(`"${resolved.predictions_pct.ridge}"`);
  expect(observedCsvRow).toContain(resolved.issued_at_utc);
  expect(observedCsvRow).toContain(resolved.id);
  await expect(history.getByLabel("Inspect saved forecast").locator("option")).toHaveCount(approved.length + 1);
  await page.reload();
  await expect(history.getByText(new RegExp(`^${approved.length + 1} saved windows`))).toBeVisible();
  await expect(page.getByRole("group", {name: "Selected forecast outcome"}).getByText("Pending", {exact: true})).toBeVisible();
  await page.clock.setSystemTime(new Date(Date.parse(newRecord.next_update_after_utc!) + 60_000));
  await page.clock.fastForward(61_000);
  await expect(page.getByLabel("Prediction date").locator("option:checked")).toHaveText(newRecord.origin);
  await expect(page.locator(".ridge dd")).toHaveText("2.345%");
});

test("a provider delay retains the last verified forecast and its prediction date", async ({page}) => {
  const manifest = JSON.parse(readFileSync("public/data/manifest.json", "utf8"));
  const status = JSON.parse(readFileSync("public/data/status.json", "utf8"));
  status.data.forecast_service = {status: "waiting_for_prices", expected_origin: latest.target_sessions[0],
    latest_origin: latest.origin, next_update_after_utc: latest.target_sessions[1] + "T21:05:00Z"};
  const body = JSON.stringify(status);
  manifest.datasets.status.sha256 = createHash("sha256").update(body).digest("hex");
  await page.route("**/data/manifest.json", route => route.fulfill({json: manifest}));
  await page.route("**/data/status.json", route => route.fulfill({contentType: "application/json", body}));
  await page.goto("./");
  await expect(page.getByLabel("Prediction date").locator("option:checked")).toHaveText(latest.origin);
  await expect(page.locator(".ridge dd")).toHaveText(latest.predictions_pct.ridge.toFixed(3) + "%");
});

test("recovered dates fill the selector without the missing-session panel or altered issue times", async ({page}) => {
  await page.goto("./");
  await expect(page.getByText(/pilot sessions have no on-time forecast/)).toHaveCount(0);
  const selector = page.getByLabel("Prediction date");
  for (const day of ["12", "13", "16", "17", "18", "19", "20", "23", "24", "25", "27"])
    await expect(selector.locator("option").filter({hasText: `2026-11-${day}`})).toHaveCount(1);
  await expect(page.locator(".ridge dd")).toHaveText(latest.predictions_pct.ridge.toFixed(3) + "%");
  const retrospective = approved.find(row => row.study === "retrospective_2026")!;
  await selector.selectOption(retrospective.id === latest.id ? "" : retrospective.id);
  await expect(page.locator(".ridge dd")).toHaveText(retrospective.predictions_pct.ridge.toFixed(3) + "%");
  await expect(page.getByRole("heading", {name: "Forecast", exact: true})).toBeVisible();
  const original = approved.find(row => row.origin === "2026-11-20")!;
  await selector.selectOption(original.id);
  await expect(page.locator(".ridge dd")).toHaveText(original.predictions_pct.ridge.toFixed(3) + "%");
  await expect(page.locator(".forecast-card .stamp")).toHaveCount(0);
  expect(original.issued_at_utc).toBe("2026-11-22T05:22:28.095106+00:00");
});

test("the public ticker keeps its dark backing and fits its card", async ({page}) => {
  await page.route("**/embed-widget/single-quote/**", route => route.fulfill({
    contentType: "text/html", body: '<body style="color:white;background:transparent">SPY quote</body>',
  }));
  await page.goto("./");
  const card = page.getByRole("region", {name: "SPY market price"});
  const ticker = card.locator("iframe");
  await expect(ticker).toHaveCSS("color-scheme", "light");
  await expect(ticker).toHaveCSS("background-color", await card.evaluate(el => getComputedStyle(el).backgroundColor));
  for (const width of [1440, 375, 320]) {
    await page.setViewportSize({width, height: 850});
    const frame = (await ticker.boundingBox())!;
    const available = await card.evaluate(el => {
      const css = getComputedStyle(el);
      return el.clientWidth - parseFloat(css.paddingLeft) - parseFloat(css.paddingRight);
    });
    expect(Math.abs(frame.width - available)).toBeLessThan(1);
    const link = (await card.getByRole("link").boundingBox())!;
    expect(link.y).toBeGreaterThanOrEqual(frame.y + frame.height);
  }
});

test("an open tab keeps verified data through a partial release and updates on its next poll", async ({page}) => {
  const manifest = JSON.parse(readFileSync("public/data/manifest.json", "utf8"));
  manifest.generated_at = new Date(Date.parse(manifest.generated_at) + 3_600_000).toISOString();
  const files = new Map<string, string>();
  for (const [key, entry] of Object.entries(manifest.datasets) as [string, {file: string; sha256: string}][]) {
    const doc = JSON.parse(readFileSync("public/data/" + entry.file, "utf8"));
    doc.generated_at = manifest.generated_at;
    if (key === "forecasts") doc.data.rows[0].predictions_pct.ridge = 3.125;
    const body = JSON.stringify(doc);
    files.set(entry.file, body);
    entry.sha256 = createHash("sha256").update(body).digest("hex");
  }
  files.set("manifest.json", JSON.stringify(manifest));
  let phase: "original" | "partial" | "complete" = "original";
  await page.route("**/data/*.json", (route) => {
    const name = new URL(route.request().url()).pathname.split("/").pop()!;
    if (phase === "original" || (phase === "partial" && name === "forecasts.json")) return route.continue();
    return route.fulfill({contentType: "application/json", body: files.get(name)});
  });
  await page.clock.install();
  await page.goto("./", {waitUntil: "domcontentloaded"});
  const ridge = page.locator(".ridge dd");
  const original = latest.predictions_pct.ridge.toFixed(3) + "%";
  await expect(ridge).toHaveText(original);
  phase = "partial";
  await page.clock.fastForward(61_000);
  await expect(page.getByText(/release check failed/)).toBeVisible();
  await expect(ridge).toHaveText(original);
  phase = "complete";
  await page.clock.fastForward(61_000);
  await expect(ridge).toHaveText("3.125%");
  await expect(page.getByText(/release check failed/)).toHaveCount(0);
});
test("one page shows three estimates on desktop and mobile", async ({page}, info) => {
  await page.route("**/embed-widget/**", (route) => route.fulfill({body: "SPY quote", contentType: "text/plain"}));
  await page.goto("./#/forecasts");
  await expect(page.getByRole("heading", {name: "SPY volatility forecast"})).toBeVisible();
  await expect(page.locator(".estimates dd")).toHaveCount(3);
  await expect(page.locator(".estimates dt")).toHaveText(["5", "20", "Ridge"]);
  await expect(page.locator(".estimates dd")).toHaveText([latest.predictions_pct.hv5, latest.predictions_pct.hv20,
    latest.predictions_pct.ridge].map(value => value.toFixed(3) + "%"));
  await expect(page.getByLabel("Prediction date").locator("option:checked")).toHaveText(latest.origin);
  await expect(page.locator(".forecast-card details, .forecast-card .stamp, .forecast-card .definition")).toHaveCount(0);
  await expect(page.locator(".ridge dd")).toHaveText(latest.predictions_pct.ridge.toFixed(3) + "%");
  await expect(page.getByRole("navigation")).toHaveCount(0);
  await page.screenshot({path: info.outputPath("forecast-desktop.png")});
  for (const width of [375, 320]) {
    await page.setViewportSize({width, height: 812});
    const positions = await page.locator(".estimates dd").evaluateAll(nodes => nodes.map(node => node.getBoundingClientRect().y));
    expect(Math.max(...positions) - Math.min(...positions)).toBeLessThan(1);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
  }
  await page.screenshot({path: info.outputPath("forecast-mobile.png")});
});

test("refresh recovers a failed forecast request", async ({page}) => {
  await page.route("**/data/forecasts.json", r => r.fulfill({status: 503}));
  await page.goto("./", {waitUntil: "domcontentloaded"});
  await expect(page.getByText("The approved dataset could not be loaded or verified.")).toBeVisible();
  await page.unroute("**/data/forecasts.json");
  await page.getByRole("button", {name: "Refresh data"}).click();
  await expect(page.locator(".ridge dd")).toHaveText(latest.predictions_pct.ridge.toFixed(3) + "%");
});

test("research charts use the verified release", async ({page}) => {
  await page.route("**/embed-widget/**", route => route.fulfill({body: "", contentType: "text/plain"}));
  await page.goto("./");
  const market = page.getByRole("region", {name: "Market history"});
  const performance = page.getByRole("region", {name: "Model performance"});
  await expect(market.locator(".recharts-area-curve")).toBeVisible();
  await expect(performance.locator(".recharts-bar-rectangle")).toHaveCount(5);
  await performance.getByText("Data table", {exact: true}).click();
  const history = JSON.parse(readFileSync("public/data/history.json", "utf8")).data;
  const ridge = history.performance.find((r: {method: string}) => r.method === "ridge");
  await expect(performance.getByRole("row").filter({hasText: "Ridge"})).toContainText(ridge.rmse.toFixed(4));
  await market.getByLabel("Market chart").selectOption("volatility");
  await expect(market.locator(".recharts-line-curve")).toHaveCount(3);
  await market.getByRole("button", {name: "5 sessions", exact: true}).click();
  await expect(market.locator(".recharts-line-curve")).toHaveCount(2);
  await market.getByLabel("Market chart").selectOption("returns");
  await expect(market.locator(".recharts-bar-rectangle").first()).toBeVisible();
  const analysis = performance.getByLabel("Model analysis chart");
  await analysis.selectOption("accuracy");
  await expect(performance.locator(".recharts-line-curve")).toHaveCount(2);
  await performance.getByRole("button", {name: "Signed error"}).click();
  await expect(performance.locator(".recharts-line-curve")).toHaveCount(1);
  await analysis.selectOption("uncertainty");
  await expect(performance.getByText(/paired repetitions/)).toBeVisible();
  await analysis.selectOption("sensitivity");
  await performance.getByRole("button", {name: "Both", exact: true}).click();
  await expect(performance.getByText("249 observations")).toBeVisible();
  await analysis.selectOption("offsets");
  await performance.getByRole("button", {name: "k = 2"}).click();
  await expect(performance.getByRole("button", {name: "k = 2"})).toHaveAttribute("aria-pressed", "true");
  await analysis.selectOption("spikes");
  await expect(performance.getByText("High-outcome origins")).toBeVisible();
  await page.setViewportSize({width: 375, height: 812});
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
});

test("the local minute quote refreshes independently of the close forecast", async ({page}) => {
  await page.addInitScript(() => {
    const flag = document.createElement("meta");
    flag.name = "local-pilot-preview"; flag.content = "enabled";
    document.addEventListener("readystatechange", () => {
      if (document.head && !flag.isConnected) document.head.append(flag);
    });
  });
  let price = 500;
  const stamp = "2026-11-23T15:31:00Z";
  await page.route("**/local/quote.json", r => r.fulfill({json: {price, as_of: stamp, fetched_at: stamp, market_open: true, delayed: false}}));
  await page.route("**/local/pilots.json", r => r.fulfill({json: []}));
  await page.clock.install();
  await page.goto("./");
  await expect(page.locator(".quote-price")).toHaveText("$500.00");
  price = 501;
  await page.clock.fastForward(61_000);
  await expect(page.locator(".quote-price")).toHaveText("$501.00");
  await expect(page.locator(".ridge dd")).toHaveText(latest.predictions_pct.ridge.toFixed(3) + "%");
});

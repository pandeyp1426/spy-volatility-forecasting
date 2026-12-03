import { expect, test } from "@playwright/test";
import { historicSet } from "../src/research/historicSet";

test("historic set shows the verified test predictions with zoom, brush, year selection and hover", async ({page}, info) => {
  await page.route("**/embed-widget/**", route => route.fulfill({body: "SPY quote", contentType: "text/plain"}));
  await page.goto("./");
  const historic = page.getByRole("region", {name: "Historic set", exact: true});
  await historic.scrollIntoViewIfNeeded();
  await expect(historic.getByText("415 test dates · 2015–2025 · Overlapping historical windows")).toBeVisible();
  await expect(historic.locator(".recharts-line-curve")).toHaveCount(2);
  await expect(historic.locator(".historic-range")).toHaveText("Jan 9, 2015 – Dec 16, 2025 · 415 dates");
  expect(await historic.evaluate(element => element.nextElementSibling?.tagName)).toBe("FOOTER");
  const fullPath = await historic.locator(".recharts-line-curve").last().getAttribute("d");
  await historic.getByRole("button", {name: "Zoom in historic set"}).click();
  await expect(historic.locator(".historic-range")).toContainText("208 dates");
  await expect(historic.locator(".recharts-line-curve").last()).not.toHaveAttribute("d", fullPath!);
  await historic.getByRole("button", {name: "Zoom out historic set"}).click();
  await expect(historic.locator(".historic-range")).toContainText("415 dates");
  const yearRows = historicSet.rows.filter(row => row.forecast_date.startsWith("2020"));
  await historic.getByLabel("Historic set year").selectOption("2020");
  await expect(historic.locator(".historic-range")).toContainText(`${yearRows.length} dates`);
  await historic.locator(".recharts-line-dots circle").first().hover();
  const tooltip = historic.locator(".historic-tooltip");
  await expect(tooltip).toBeVisible();
  await expect(tooltip.getByText(yearRows[0].ridge_pct.toFixed(3) + "%", {exact: true})).toBeVisible();
  await expect(tooltip.getByText(yearRows[0].observed_pct.toFixed(3) + "%", {exact: true})).toBeVisible();
  await historic.getByRole("heading").hover();
  await historic.screenshot({path: info.outputPath("historic-set-desktop.png")});
  const beforeBrush = await historic.locator(".historic-range").textContent();
  const handle = (await historic.locator(".recharts-brush-traveller").first().boundingBox())!;
  await page.mouse.move(handle.x + handle.width / 2, handle.y + handle.height / 2);
  await page.mouse.down();
  await page.mouse.move(handle.x + handle.width / 2 + 25, handle.y + handle.height / 2, {steps: 6});
  await page.mouse.up();
  await expect(historic.locator(".historic-range")).not.toHaveText(beforeBrush!);
  await historic.getByRole("button", {name: "Reset", exact: true}).click();
  await expect(historic.locator(".historic-range")).toContainText("415 dates");
  await expect(historic.getByRole("button", {name: "Reset", exact: true})).toBeDisabled();
  for (const width of [375, 320]) {
    await page.setViewportSize({width, height: 850});
    await historic.scrollIntoViewIfNeeded();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await historic.getByLabel("Historic set year").selectOption("2020");
    await historic.getByRole("button", {name: "Zoom in historic set"}).click();
    await expect(historic.locator(".historic-range")).toContainText(`${Math.max(10, Math.round(yearRows.length / 2))} dates`);
    await historic.getByRole("button", {name: "Reset", exact: true}).click();
    await historic.screenshot({path: info.outputPath(`historic-set-${width}.png`)});
  }
});

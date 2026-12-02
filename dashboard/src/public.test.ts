import { readFileSync } from "node:fs";
import { describe, it, expect } from "vitest";
import {
  forecastSchema,
  manifestSchema,
  schemas,
  type Forecast,
} from "./types/public";
import { rangeStart } from "./pages/Market";
import { filterRows } from "./pages/Explorer";
import { chartCsv } from "./components/ResearchCharts";
import { dataUrl } from "./services/data";
import { ForecastReport } from "./models/ForecastReport";
import { historyRows } from "./components/ForecastHistory";
import { outcomeLabel } from "./components/ForecastOutcome";
const read = (name: string) =>
  JSON.parse(readFileSync("public/data/" + name + ".json", "utf8"));
const pilot: Forecast = forecastSchema.parse(
  read("forecasts").data.rows.find(
    (f: Forecast) => f.study === "manual_pilot_2026",
  ),
);
describe("public research release", () => {
  it("keeps the continuous feed separate from formal evidence and outcomes across years", () => {
    const operational = {...pilot, study: "operational", timing: "operational",
      origin: "2026-12-31", target_sessions: ["2027-01-04", "2027-01-05", "2027-01-06", "2027-01-07", "2027-01-08"],
      next_update_after_utc: "2027-01-04T21:05:00Z", outcome_status: "pending", outcome: undefined};
    const row = forecastSchema.parse(operational);
    expect(new ForecastReport(row).studyLabel).toBe("Operational forecast");
    expect(outcomeLabel(row)).toBe("Pending");
    expect(forecastSchema.safeParse({...operational, origin: "2027-01-04"}).success).toBe(true);
    expect(forecastSchema.safeParse({...operational, origin: "2028-01-03"}).success).toBe(true);
    expect(forecastSchema.safeParse({...operational, outcome_status: "observed", outcome: pilot.outcome}).success).toBe(true);
    expect(forecastSchema.safeParse({...operational, outcome_status: "withheld"}).success).toBe(false);
    expect(forecastSchema.safeParse({...operational, study: "formal_2027"}).success).toBe(false);
    expect(forecastSchema.safeParse({...operational, next_update_after_utc: undefined}).success).toBe(false);
  });
  it("keeps future target windows and distinguishes missing outcomes from a real zero", () => {
    const pending: Forecast = {...pilot, id: "1".repeat(64), origin: "2026-11-27",
      target_sessions: ["2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"],
      outcome: undefined, outcome_status: "pending"};
    const zero = {...pilot, outcome: {...pilot.outcome!, observed_pct: 0}};
    expect(historyRows([pending, zero], "all").map(point => [point.end, point.observed])).toEqual([
      [pilot.target_sessions[4], 0], ["2026-12-04", null],
    ]);
    expect(historyRows([pending, zero], "pending").map(point => point.record.id)).toEqual([pending.id]);
    expect(outcomeLabel(zero)).toBe("Observed · 0.000%");
    expect(outcomeLabel(pending)).toBe("Pending");
    expect(outcomeLabel({...pending, outcome_status: "withheld"})).toMatch(/Withheld/);
  });
  it("labels reconstructions with calculation time and rejects on-time or formal aliases", () => {
    const retrospective = {...pilot, study: "retrospective_2026", timing: "retrospective",
      issued_at_utc: undefined, calculated_at_utc: "2026-11-28T21:19:35Z"};
    const record = forecastSchema.parse(retrospective);
    const report = new ForecastReport(record);
    expect(report.studyLabel).toBe("Retrospective estimate");
    expect(report.timestampLabel).toBe("Calculated");
    expect(report.timestamp).toBe(retrospective.calculated_at_utc);
    expect(forecastSchema.safeParse({...retrospective, timing: "local_on_time"}).success).toBe(false);
    expect(forecastSchema.safeParse({...retrospective, issued_at_utc: pilot.issued_at_utc}).success).toBe(false);
    expect(forecastSchema.safeParse({...retrospective, origin: "2027-01-04"}).success).toBe(false);
    expect(forecastSchema.safeParse({...retrospective, study: "formal_2027"}).success).toBe(false);
  });
  it("uses model input order and converts only decimal predictors to percent", () => {
    const report = new ForecastReport(pilot);
    expect(report.inputs.map(input => input.key)).toEqual([
      "log_return", "volatility_5", "volatility_10", "volatility_20", "momentum_5",
    ]);
    for (const input of report.inputs)
      expect(input.percent).toEqual(100 * pilot.predictors[input.key]);
    expect(report.estimates[0].percent).toEqual(pilot.predictions_pct.ridge);
    expect(report.studyLabel).toBe("Late pilot");
    expect(report.comparison("signed_error_pp").values[0].value).toBe(pilot.outcome!.signed_error_pp.ridge);
    expect(report.comparison("levels").values.at(-1)?.value).toBe(pilot.outcome!.observed_pct);
    const pending = new ForecastReport({...pilot, outcome: undefined, outcome_status: "pending"});
    expect(pending.comparison("absolute_error_pp")).toEqual(pending.comparison("levels"));
    expect(pending.comparison("levels").values).toHaveLength(3);
  });
  it("resolves every typed dataset below the Pages path", () => {
    const manifest = manifestSchema.parse(read("manifest"));
    for (const key of Object.keys(schemas) as (keyof typeof schemas)[]) {
      expect(dataUrl(manifest.datasets[key].file)).toBe(
        "/spy-volatility-forecasting/data/" + key + ".json",
      );
      expect(schemas[key].safeParse(read(key).data).success).toBe(true);
    }
  });
  it("retains verified pilot values and missing observations", () => {
    expect(pilot.predictions_pct.ridge).toBeCloseTo(1.6372786661, 9);
    expect(pilot.outcome?.observed_pct).toBeCloseTo(0.6995661397, 9);
    expect(read("market").data.rows[0].log_return).toBeNull();
    expect(chartCsv([{ v: null }], [{ label: "Vol", value: (r) => r.v }])).toBe(
      '"Vol"\r\n""',
    );
  });
  it("accepts pending and withheld records without a numeric outcome", () => {
    const pending = { ...pilot, outcome: undefined, outcome_status: "pending" };
    expect(forecastSchema.safeParse(pending).success).toBe(true);
    const formal = {
      ...pending,
      study: "formal_2027",
      origin: "2027-01-04",
      timing: "local_on_time",
      outcome_status: "withheld",
    };
    expect(forecastSchema.safeParse(formal).success).toBe(true);
    expect(
      forecastSchema.safeParse({ ...formal, outcome: pilot.outcome }).success,
    ).toBe(false);
    expect(
      forecastSchema.safeParse({ ...formal, comparison: { ridge: 1 } }).success,
    ).toBe(false);
  });
  it("filters records by origin and study and sorts by the selected method", () => {
    const second = {
      ...pilot,
      origin: "2026-11-12",
      study: "pilot_2026" as const,
      predictions_pct: { ...pilot.predictions_pct, hv20: 3 },
    };
    expect(
      filterRows([pilot, second], "", "all", "", "", "highest", "hv20")[0],
    ).toBe(second);
    expect(
      filterRows(
        [pilot, second],
        "November",
        "all",
        "",
        "2026-11-11",
        "oldest",
        "ridge",
      ),
    ).toEqual([pilot]);
    expect(
      filterRows([pilot], "", "formal_2027", "", "", "newest", "ridge"),
    ).toEqual([]);
  });
  it("filters calendar ranges against archived coverage including leap years", () => {
    expect(rangeStart("2024-03-31", 1)).toBe("2024-02-29");
    expect(rangeStart("2025-12-31", 0)).toBe("");
  });
});

import { describe, expect, it } from "vitest";
import { historicSet } from "./historicSet";

describe("published historical test projection", () => {
  it("retains the complete fixed sample and reproduces reported Ridge errors", () => {
    expect(historicSet.rows).toHaveLength(415);
    const dates = historicSet.rows.map(row => row.forecast_date);
    expect(new Set(dates).size).toBe(415);
    expect(dates).toEqual([...dates].sort());
    expect(dates[0]).toBe(historicSet.first_date);
    expect(dates.at(-1)).toBe(historicSet.last_date);
    for (const row of historicSet.rows) {
      expect(row.forecast_date < row.target_start && row.target_start < row.target_end).toBe(true);
      expect(row.target_end <= "2025-12-31").toBe(true);
      expect(Number.isFinite(row.ridge_pct) && row.ridge_pct >= 0).toBe(true);
      expect(Number.isFinite(row.observed_pct) && row.observed_pct >= 0).toBe(true);
    }
    const errors = historicSet.rows.map(row => row.ridge_pct - row.observed_pct);
    const ridge = historicSet.metrics.find(row => row.model === "Ridge")!;
    expect(ridge.n).toBe(errors.length);
    expect(errors.reduce((total, value) => total + Math.abs(value), 0) / errors.length).toBeCloseTo(ridge.mae_pp, 12);
    expect(Math.sqrt(errors.reduce((total, value) => total + value * value, 0) / errors.length)).toBeCloseTo(ridge.rmse_pp, 12);
    expect(errors.reduce((total, value) => total + value, 0) / errors.length).toBeCloseTo(ridge.bias_pp, 12);
    expect(historicSet.model_sha256).toBe("b9fb8225931f0f0e0ce55a6862842baa011f6b0479b0250a54294331dd34a85c");
  });
});

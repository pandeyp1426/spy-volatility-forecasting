import type { Forecast } from "../types/public";

export function outcomeLabel(record: Forecast) {
  if (record.outcome_status === "withheld") return "Withheld under the 2027 protocol";
  return record.outcome ? `Observed · ${record.outcome.observed_pct.toFixed(3)}%` : "Pending";
}

export default function ForecastOutcome({ record }: { record: Forecast }) {
  return <div className="forecast-outcome" data-state={record.outcome_status} role="group" aria-label="Selected forecast outcome">
    <span className="outcome-caption">Outcome</span>
    <strong>{record.outcome ? `${record.outcome.observed_pct.toFixed(3)}%` :
      record.outcome_status === "withheld" ? "Withheld" : "Pending"}</strong>
  </div>;
}

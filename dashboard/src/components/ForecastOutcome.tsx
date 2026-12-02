import type { Forecast } from "../types/public";
import { eastern, session } from "../services/format";

export function outcomeLabel(record: Forecast) {
  if (record.study === "operational") return "Not evaluated";
  if (record.outcome_status === "withheld") return "Withheld under the 2027 protocol";
  return record.outcome ? `Observed · ${record.outcome.observed_pct.toFixed(3)}%` : "Pending";
}

export default function ForecastOutcome({ record }: { record: Forecast }) {
  return <div className="forecast-outcome" data-state={record.outcome_status} role="group" aria-label="Selected forecast outcome">
    <div><span className="outcome-caption">Outcome</span><strong>{outcomeLabel(record)}</strong></div>
    <p>{record.outcome ? <>Five-session realized volatility · collected {eastern(record.outcome.acquired_at_utc)}</> :
      record.study === "operational" ? "Website forecasts are separate from the research study; realized outcomes are not published for this feed." :
      record.outcome_status === "withheld" ? "Formal outcomes and comparisons remain embargoed." :
      <>Window ends {session(record.target_sessions[4])}, {record.target_sessions[4].slice(0, 4)}. Updates after the final close and verified collection.</>}</p>
  </div>;
}

import { lazy, Suspense, useState } from "react";
import { useForecasts } from "../services/forecasts";
import { session } from "../services/format";
import { MarketQuote } from "../components/MarketQuote";
import ForecastOutcome from "../components/ForecastOutcome";
const ForecastHistory = lazy(() => import("../components/ForecastHistory"));
const Market = lazy(() => import("./Market"));
const Performance = lazy(() => import("./Performance"));
const HistoricSet = lazy(() => import("../components/HistoricSet"));
const models = [{method: "hv5", label: "5"}, {method: "hv20", label: "20"}, {method: "ridge", label: "Ridge"}] as const;

export default function Overview() {
  const forecasts = useForecasts();
  const [selected, setSelected] = useState("");
  const rows = forecasts.data?.rows ?? [];
  const row = rows.find(record => record.id === selected) ?? rows[0];
  return (
    <>
      <MarketQuote />
      <section className="forecast-card" aria-labelledby="forecast-title">
        <header className="research-head">
          <h2 id="forecast-title">Forecast</h2>
          {rows.length > 0 && <label className="record-select">Prediction date
            <select value={rows.some(record => record.id === selected) ? selected : ""} onChange={e => setSelected(e.target.value)}>
              <option value="">{rows[0].origin}</option>
              {rows.slice(1).map(record => <option key={record.id} value={record.id}>{record.origin}</option>)}
            </select>
          </label>}
        </header>
        {row ? <>
          <p className="window" title={row.target_sessions.map(session).join(", ")}>
            <span>Forecast window</span>
            {session(row.target_sessions[0])}{row.target_sessions[0].slice(0, 4) !== row.target_sessions[4].slice(0, 4) && `, ${row.target_sessions[0].slice(0, 4)}`} – {session(row.target_sessions[4])}, {row.target_sessions[4].slice(0, 4)}
          </p>
          <dl className="estimates">
            {models.map(({method, label}) => (
              <div key={method} className={method}><dt>{label}</dt><dd>{row.predictions_pct[method].toFixed(3)}%</dd></div>
            ))}
          </dl>
          <ForecastOutcome record={row} />
        </> : <p role="status">{forecasts.error ?? (forecasts.loading ? "Loading forecast…" : "No forecast available.")}</p>}
        {forecasts.localError && <p role="status">{forecasts.localError}</p>}
      </section>
      {row && <Suspense fallback={<p role="status">Loading forecast history…</p>}>
        <ForecastHistory records={rows} selected={row} onSelect={setSelected} />
      </Suspense>}
      <div className="analysis-grid">
        <Suspense fallback={<p role="status">Loading research charts…</p>}>
          <Performance />
          <Market />
        </Suspense>
      </div>
      <Suspense fallback={<p role="status">Loading historic set…</p>}>
        <HistoricSet />
      </Suspense>
    </>
  );
}

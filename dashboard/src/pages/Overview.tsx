import { lazy, Suspense, useState } from "react";
import { useForecasts } from "../services/forecasts";
import { useDataset } from "../services/data";
import { ForecastReport } from "../models/ForecastReport";
import { eastern, session } from "../services/format";
import { MarketQuote } from "../components/MarketQuote";
import ForecastOutcome from "../components/ForecastOutcome";
const ForecastHistory = lazy(() => import("../components/ForecastHistory"));
const Market = lazy(() => import("./Market"));
const Performance = lazy(() => import("./Performance"));
const ForecastBreakdown = lazy(() => import("../components/Forecast").then(module => ({default: module.ForecastBreakdown})));

export default function Overview() {
  const forecasts = useForecasts();
  const service = useDataset("status").data?.forecast_service;
  const [selected, setSelected] = useState("");
  const [detailsOpen, setDetailsOpen] = useState(false);
  const rows = forecasts.data?.rows ?? [];
  const row = rows.find(record => record.id === selected) ?? rows[0];
  const report = row && new ForecastReport(row);
  const nextUpdate = service?.next_update_after_utc ?? row?.next_update_after_utc;
  return (
    <>
      <MarketQuote />
      <section className="forecast-card" aria-labelledby="forecast-title">
        <header className="research-head">
          <h2 id="forecast-title">{row?.study === "operational" ? "Next five trading sessions" :
            `Five-session ${row?.timing === "retrospective" ? "estimate" : "forecast"}`}</h2>
          {rows.length > 1 && <label className="record-select">Based on close
            <select value={rows.some(record => record.id === selected) ? selected : ""} onChange={e => setSelected(e.target.value)}>
              <option value="">Latest · {rows[0].origin}</option>
              {rows.slice(1).map(record => <option key={record.id} value={record.id}>{record.origin}</option>)}
            </select>
          </label>}
        </header>
        {row && report ? <>
          <p className="window" title={row.target_sessions.map(session).join(", ")}>
            {session(row.target_sessions[0])} – {session(row.target_sessions[4])}, {row.target_sessions[4].slice(0, 4)}
          </p>
          <p className="definition">Expected standard deviation of daily returns across this window.</p>
          {row.study === "operational" && <p className="panel-desc">Uses the {session(row.origin)} closing prices.
            A new forecast follows each completed trading day.</p>}
          {nextUpdate && row.id === rows[0].id && <p className="stamp" role="status">
            {service?.status === "waiting_for_prices"
              ? `Waiting for verified prices for ${session(service.expected_origin)}, ${service.expected_origin.slice(0, 4)}. Showing the latest available forecast.`
              : Date.now() > Date.parse(nextUpdate)
              ? "Waiting for a newer forecast. Showing the latest verified window."
              : `Next automatic update after ${eastern(nextUpdate)}.`}
            {" "}This page checks for updates every minute.
          </p>}
          <dl className="estimates">
            {report.estimates.map(({method, label, percent}) => (
              <div key={method} className={method}><dt>{label}</dt><dd>{percent.toFixed(3)}%</dd></div>
            ))}
          </dl>
          <ForecastOutcome record={row} />
          <p className="stamp">{report.studyLabel} · {session(row.origin)} close · {report.timestampLabel} {eastern(report.timestamp)}</p>
          <details className="model-details" onToggle={e => setDetailsOpen(e.currentTarget.open)}>
            <summary>Model inputs and forecast breakdown</summary>
            {detailsOpen && <Suspense fallback={<p role="status">Loading model details…</p>}>
              <ForecastBreakdown key={row.id} report={report} />
            </Suspense>}
          </details>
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
    </>
  );
}

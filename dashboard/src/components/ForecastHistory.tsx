import { useState } from "react";
import { Brush, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { axis, ChartData, grid, methodColors } from "./ResearchCharts";
import { ForecastReport } from "../models/ForecastReport";
import { outcomeLabel } from "./ForecastOutcome";
import { eastern, session } from "../services/format";
import { methods, methodNames, type Forecast } from "../types/public";

type Series = typeof methods[number] | "observed";
type Status = "all" | Forecast["outcome_status"];
const series = ["ridge", "hv20", "hv5", "observed"] as const;
const names = { ...methodNames, ridge: "Ridge", observed: "Observed outcome" };
const colors = { ...methodColors, observed: "#f1f5fb" };

export function historyRows(records: Forecast[], status: Status) {
  return records.filter(record => status === "all" || record.outcome_status === status)
    .map(record => ({ record, end: record.target_sessions[4], ...record.predictions_pct,
      observed: record.outcome?.observed_pct ?? null }))
    .sort((a, b) => a.end.localeCompare(b.end) || a.record.origin.localeCompare(b.record.origin));
}
type Point = ReturnType<typeof historyRows>[number];

function HistoryTooltip({ active, payload }: { active?: boolean; payload?: { payload: Point }[] }) {
  const point = payload?.[0]?.payload;
  if (!active || !point) return null;
  const { record } = point;
  const report = new ForecastReport(record);
  return <div className="history-tooltip">
    <strong>{session(record.target_sessions[0])} – {session(point.end)}, {point.end.slice(0, 4)}</strong>
    <p>Origin {record.origin} · {report.studyLabel}</p>
    <dl>{series.map(key => <div key={key}>
      <dt style={{ color: colors[key] }}>{names[key]}</dt>
      <dd>{key === "observed" ? outcomeLabel(record) : point[key].toFixed(3) + "%"}</dd>
    </div>)}</dl>
    <small>{report.timestampLabel} {eastern(report.timestamp)}</small>
    <small>Click to inspect this saved window.</small>
  </div>;
}

export default function ForecastHistory({ records, selected, onSelect }: {
  records: Forecast[]; selected: Forecast; onSelect: (id: string) => void;
}) {
  const [status, setStatus] = useState<Status>("all");
  const [visible, setVisible] = useState<Series[]>([...series]);
  const data = historyRows(records, status);
  const observed = records.filter(record => record.outcome_status === "observed").length;
  const pending = records.filter(record => record.outcome_status === "pending").length;
  const withheld = records.filter(record => record.outcome_status === "withheld").length;
  function toggle(key: Series) {
    setVisible(current => current.includes(key) ? current.filter(item => item !== key) : [...current, key]);
  }
  return <section className="research-card forecast-history" aria-labelledby="history-title">
    <header className="research-head">
      <div><h2 id="history-title">Forecast history & outcomes</h2>
        <p className="panel-desc">{records.length} saved windows · {observed} observed · {pending} pending{withheld > 0 && ` · ${withheld} withheld`}</p></div>
      <label className="record-select">Show outcomes <select aria-label="History outcome filter" value={status} onChange={event => setStatus(event.target.value as Status)}>
        <option value="all">All windows</option><option value="pending">Pending</option>
        <option value="observed">Observed</option><option value="withheld">Withheld</option>
      </select></label>
    </header>
    <p className="panel-desc">Each point is one five-session volatility estimate, plotted at the window’s final session. Saved predictions stay in the archive as new forecasts and outcomes arrive.</p>
    <div className="rc-toggle-group" role="group" aria-label="Forecast chart series">
      {series.map(key => <button type="button" key={key} aria-pressed={visible.includes(key)} onClick={() => toggle(key)}>
        <i style={{ background: colors[key] }} aria-hidden="true" />{names[key]}
      </button>)}
    </div>
    {data.length ? <>
      <p className="rc-y-unit">Daily log-return volatility (%)</p>
      <div className="history-plot" role="group" aria-label="Saved five-session volatility chart">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart key={status} data={data} accessibilityLayer margin={{ top: 16, right: 16, left: 0, bottom: 4 }}
            onClick={state => {
              const point = data.find(item => item.end === state?.activeLabel);
              if (point) onSelect(point.record.id);
            }}>
            {grid}
            <XAxis {...axis} dataKey="end" tickFormatter={session} minTickGap={28} />
            <YAxis {...axis} width={46} domain={[0, "auto"]} tickFormatter={value => `${value}%`} />
            <Tooltip content={<HistoryTooltip />} />
            {data.some(point => point.record.id === selected.id) && <ReferenceLine x={selected.target_sessions[4]} stroke="#61798d" strokeDasharray="3 4" />}
            {series.filter(key => visible.includes(key) && (key !== "observed" || data.some(point => point.observed !== null))).map(key => <Line key={key} dataKey={key} name={names[key]} type="linear"
              stroke={colors[key]} strokeWidth={key === "ridge" ? 2.6 : 1.8} strokeDasharray={key === "observed" ? "5 4" : undefined}
              dot={{ r: 3 }} activeDot={{ r: 6 }} connectNulls={false} isAnimationActive={false} />)}
            {data.length > 1 && <Brush dataKey="end" height={26} travellerWidth={12} stroke="#647b90" fill="#101c29" tickFormatter={session} />}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <p className="rc-x-label">Final target session · drag the handles to zoom</p>
    </> : <p className="rc-empty">No saved windows match this outcome status.</p>}
    <div className="history-inspect">
      <label className="record-select">Inspect saved window <select aria-label="Inspect saved forecast" value={selected.id} onChange={event => onSelect(event.target.value)}>
        {records.map(record => <option key={record.id} value={record.id}>{record.origin} · {outcomeLabel(record)}</option>)}
      </select></label>
      <p className="panel-desc">Selected origin {selected.origin} · {new ForecastReport(selected).studyLabel} · {outcomeLabel(selected)}</p>
      <p className="rc-note">Pending and withheld outcomes have no plotted value. Retrospective estimates keep their calculation time.</p>
    </div>
    <ChartData name="saved-volatility-forecasts" rows={data} columns={[
      {label: "Origin", value: point => point.record.origin},
      {label: "Window start", value: point => point.record.target_sessions[0]},
      {label: "Window end", value: point => point.end},
      {label: "Record type", value: point => new ForecastReport(point.record).studyLabel},
      {label: "Issued at (UTC)", value: point => point.record.issued_at_utc ?? null},
      {label: "Calculated at (UTC)", value: point => point.record.calculated_at_utc ?? null},
      ...methods.map(key => ({label: methodNames[key] + " (%)", value: (point: Point) => point[key]})),
      {label: "Outcome status", value: point => point.record.outcome_status},
      {label: "Observed (%)", value: point => point.observed},
      {label: "Outcome acquired at (UTC)", value: point => point.record.outcome?.acquired_at_utc ?? null},
      ...methods.map(key => ({label: methodNames[key] + " signed error (pp)",
        value: (point: Point) => point.record.outcome?.signed_error_pp[key] ?? null})),
      ...methods.map(key => ({label: methodNames[key] + " absolute error (pp)",
        value: (point: Point) => point.record.outcome?.absolute_error_pp[key] ?? null})),
      ...(["log_return", "volatility_5", "volatility_10", "volatility_20", "momentum_5"] as const)
        .map(key => ({label: "Input " + key + " (decimal)", value: (point: Point) => point.record.predictors[key]})),
      {label: "Input acquired at (UTC)", value: point => point.record.acquired_at_utc},
      {label: "Model ID", value: point => point.record.model_id},
      {label: "Forecast evidence ID", value: point => point.record.id},
    ]} />
  </section>;
}

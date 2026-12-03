import { useState } from "react";
import { Brush, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { historicSet } from "../research/historicSet";
import { axis, ChartLegend, grid, methodColors } from "./ResearchCharts";

const points = historicSet.rows.map(row => ({...row, time: Date.parse(row.forecast_date + "T12:00:00Z")}));
const last = points.length - 1;
const years = [...new Set(points.map(row => row.forecast_date.slice(0, 4)))];
const dateFormat = new Intl.DateTimeFormat("en-US", {month: "short", day: "numeric", year: "numeric", timeZone: "UTC"});
const shortFormat = new Intl.DateTimeFormat("en-US", {month: "short", year: "2-digit", timeZone: "UTC"});
const date = (day: string) => dateFormat.format(new Date(day + "T12:00:00Z"));
type Point = typeof points[number];

function HistoricTooltip({active, payload}: {active?: boolean; payload?: {payload: Point}[]}) {
  const point = payload?.[0]?.payload;
  if (!active || !point) return null;
  return <div className="history-tooltip historic-tooltip">
    <strong>{date(point.forecast_date)}</strong>
    <p>{date(point.target_start)} – {date(point.target_end)}</p>
    <dl>
      <div><dt style={{color: methodColors.ridge}}>Ridge</dt><dd>{point.ridge_pct.toFixed(3)}%</dd></div>
      <div><dt>Observed</dt><dd>{point.observed_pct.toFixed(3)}%</dd></div>
    </dl>
  </div>;
}

export default function HistoricSet() {
  const [range, setRange] = useState({startIndex: 0, endIndex: last});
  const [year, setYear] = useState("all");
  const count = range.endIndex - range.startIndex + 1;
  const full = range.startIndex === 0 && range.endIndex === last;

  function zoom(factor: number) {
    const size = Math.min(points.length, Math.max(10, Math.round(count * factor)));
    const center = (range.startIndex + range.endIndex) / 2;
    const startIndex = Math.max(0, Math.min(points.length - size, Math.round(center - (size - 1) / 2)));
    setRange({startIndex, endIndex: startIndex + size - 1});
    setYear("custom");
  }

  function selectYear(value: string) {
    setYear(value);
    if (value === "all") setRange({startIndex: 0, endIndex: last});
    else {
      const indices = points.flatMap((row, index) => row.forecast_date.startsWith(value) ? [index] : []);
      setRange({startIndex: indices[0], endIndex: indices[indices.length - 1]});
    }
  }

  return <section className="research-card historic-set" aria-labelledby="historic-set-title">
    <header className="research-head">
      <div>
        <h2 id="historic-set-title">Historic set</h2>
        <p className="panel-desc">{historicSet.n} test dates · 2015–2025 · Overlapping historical windows</p>
      </div>
      <div className="historic-controls">
        <label className="record-select"><span className="historic-year-label">Year </span>
          <select aria-label="Historic set year" value={year} onChange={event => selectYear(event.target.value)}>
            <option value="all">All years</option>
            {year === "custom" && <option value="custom" disabled>Custom range</option>}
            {years.map(value => <option key={value}>{value}</option>)}
          </select>
        </label>
        <button type="button" aria-label="Zoom in historic set" disabled={count <= 10} onClick={() => zoom(.5)}>+</button>
        <button type="button" aria-label="Zoom out historic set" disabled={full} onClick={() => zoom(2)}>−</button>
        <button type="button" disabled={full} onClick={() => selectYear("all")}>Reset</button>
      </div>
    </header>
    <div className="historic-chart-head">
      <span className="unit">Volatility (%)</span>
      <ChartLegend items={[{name: "Ridge", color: methodColors.ridge}, {name: "Observed", color: "#e4eaf1"}]} />
    </div>
    <div className="historic-plot" role="group" aria-label="Historical Ridge predictions and observed volatility">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={points} accessibilityLayer margin={{top: 12, right: 12, left: 0, bottom: 4}}>
          {grid}
          <XAxis {...axis} dataKey="time" type="number" scale="time" domain={["dataMin", "dataMax"]}
            tickFormatter={value => count > 80 ? String(new Date(value).getUTCFullYear()) : shortFormat.format(new Date(value))}
            minTickGap={36} />
          <YAxis {...axis} width={43} domain={[0, "auto"]} tickFormatter={value => `${value}%`} />
          <Tooltip content={<HistoricTooltip />} />
          <Line dataKey="observed_pct" name="Observed" stroke="#e4eaf1" strokeWidth={1.7}
            dot={count <= 40 ? {r: 2} : false} activeDot={{r: 5}} isAnimationActive={false} />
          <Line dataKey="ridge_pct" name="Ridge" stroke={methodColors.ridge} strokeWidth={2.2}
            dot={count <= 40 ? {r: 2} : false} activeDot={{r: 5}} isAnimationActive={false} />
          <Brush dataKey="forecast_date" height={30} travellerWidth={12} stroke="#647b90" fill="#101c29"
            startIndex={range.startIndex} endIndex={range.endIndex}
            tickFormatter={value => value.slice(0, 4)}
            onChange={next => {
              if (next.startIndex !== undefined && next.endIndex !== undefined) {
                setRange({startIndex: next.startIndex, endIndex: next.endIndex});
                setYear("custom");
              }
            }} />
        </LineChart>
      </ResponsiveContainer>
    </div>
    <p className="historic-range" aria-live="polite">
      {date(points[range.startIndex].forecast_date)} – {date(points[range.endIndex].forecast_date)} · {count} dates
    </p>
  </section>;
}

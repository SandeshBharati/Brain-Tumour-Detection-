import { useEffect, useRef, useState } from "react";
import { classLabel } from "../format";

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const share = (n, total) => (total ? `${Math.round((n / total) * 100)}%` : "0%");

/** "2026-03-10" as a readable day, without the time-zone shift new Date("2026-03-10") would cause. */
function dayLabel(iso, withYear) {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString(undefined, { day: "numeric", month: "short", ...(withYear && { year: "numeric" }) });
}

/** Whole-number axis ticks from 0 up to at least `max`. */
function countTicks(max) {
  const rough = Math.max(max, 1) / 4;
  const power = 10 ** Math.floor(Math.log10(Math.max(rough, 1)));
  const step = Math.max(1, [1, 2, 5, 10].map((m) => m * power).find((s) => s >= rough));
  return Array.from({ length: Math.ceil(Math.max(max, 1) / step) + 1 }, (_, i) => i * step);
}

/** Predictions per class. One colour: the labels identify the classes, bar length shows the count. */
export function ClassBarChart({ rows, total }) {
  const max = Math.max(...rows.map((r) => r.count), 1);
  return (
    <ul className="bars">
      {rows.map((r) => (
        <li key={r.predicted_class} title={`${classLabel(r.predicted_class)}: ${plural(r.count, "prediction")} (${share(r.count, total)})`}>
          <span className="bars-label">{classLabel(r.predicted_class)}</span>
          <span className="bars-track" aria-hidden="true"><span className="bars-fill" style={{ width: `${(r.count / max) * 100}%` }} /></span>
          <span className="bars-value">{r.count}</span>
        </li>
      ))}
    </ul>
  );
}

const HEIGHT = 230, TOP = 12, BOTTOM = 28, LEFT = 34, RIGHT = 14;

/** Predictions per day, with a readout for the nearest day (mouse, touch or arrow keys). */
export function DailyLineChart({ rows }) {
  const box = useRef(null);
  const [width, setWidth] = useState(0);
  const [active, setActive] = useState(null);

  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(box.current);
    return () => observer.disconnect();
  }, []);
  useEffect(() => setActive(null), [rows]);

  const ticks = countTicks(Math.max(...rows.map((r) => r.count)));
  const top = ticks[ticks.length - 1];
  const innerWidth = Math.max(width - LEFT - RIGHT, 1);
  const x = (i) => LEFT + (rows.length === 1 ? innerWidth / 2 : (i / (rows.length - 1)) * innerWidth);
  const y = (count) => TOP + (1 - count / top) * (HEIGHT - TOP - BOTTOM);
  const labelStep = Math.max(1, Math.ceil(rows.length / Math.max(2, Math.floor(innerWidth / 75))));
  const total = rows.reduce((sum, r) => sum + r.count, 0);
  const busy = rows.filter((r) => r.count > 0);
  const point = active === null ? null : rows[active];

  function onPointer(e) {
    const ratio = (e.clientX - box.current.getBoundingClientRect().left - LEFT) / innerWidth;
    setActive(Math.min(rows.length - 1, Math.max(0, Math.round(ratio * (rows.length - 1)))));
  }
  function onKeyDown(e) {
    const last = rows.length - 1, now = active ?? last;
    const next = { ArrowLeft: Math.max(0, now - 1), ArrowRight: Math.min(last, now + 1), Home: 0, End: last }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    setActive(next);
  }

  return (
    <>
      <div className="line-chart" ref={box} style={{ height: HEIGHT }}>
        {width > 0 && (
          <svg width={width} height={HEIGHT} role="img" tabIndex={0} onPointerMove={onPointer} onPointerDown={onPointer}
            onPointerLeave={() => setActive(null)} onKeyDown={onKeyDown} onFocus={() => setActive((a) => a ?? rows.length - 1)} onBlur={() => setActive(null)}
            aria-label={`Predictions per day, ${dayLabel(rows[0].day, true)} to ${dayLabel(rows[rows.length - 1].day, true)}: ${total} in total. Use the arrow keys to read each day.`}>
            {ticks.map((t) => (
              <g key={t}>
                <line className="grid-line" x1={LEFT} x2={width - RIGHT} y1={y(t)} y2={y(t)} />
                <text className="tick" x={LEFT - 8} y={y(t) + 4} textAnchor="end">{t}</text>
              </g>
            ))}
            {rows.map((r, i) => (rows.length - 1 - i) % labelStep === 0 && x(i) > LEFT + 12 && (
              <text key={r.day} className="tick" x={i === rows.length - 1 && rows.length > 1 ? width : x(i)} y={HEIGHT - 8}
                textAnchor={i === rows.length - 1 && rows.length > 1 ? "end" : "middle"}>{dayLabel(r.day)}</text>
            ))}
            <polyline className="trend-line" points={rows.map((r, i) => `${x(i)},${y(r.count)}`).join(" ")} />
            {rows.length === 1 && <circle className="trend-dot" cx={x(0)} cy={y(rows[0].count)} r="5" />}
            {point && (
              <>
                <line className="crosshair" x1={x(active)} x2={x(active)} y1={TOP} y2={HEIGHT - BOTTOM} />
                <circle className="trend-dot" cx={x(active)} cy={y(point.count)} r="5" />
              </>
            )}
          </svg>
        )}
        {point && (
          <div className="chart-tip" role="status" style={{ left: Math.min(Math.max(x(active), 70), Math.max(width - 70, 70)) }}>
            <strong>{plural(point.count, "prediction")}</strong><span>{dayLabel(point.day, true)}</span>
          </div>
        )}
      </div>
      <details className="chart-table">
        <summary>View as table</summary>
        {busy.length ? (
          <div className="chart-table-scroll">
            <table>
              <thead><tr><th>Day</th><th>Predictions</th></tr></thead>
              <tbody>{busy.map((r) => <tr key={r.day}><td>{dayLabel(r.day, true)}</td><td>{r.count}</td></tr>)}</tbody>
            </table>
            {busy.length < rows.length && <p className="muted small">Days without predictions are left out.</p>}
          </div>
        ) : <p className="muted small">No predictions in this period.</p>}
      </details>
    </>
  );
}

/** One bar split by status. The legend carries names, counts and shares, so colour is never needed alone. */
export function StatusBar({ parts }) {
  const total = parts.reduce((sum, p) => sum + p.count, 0);
  return (
    <>
      <div className="status-bar" aria-hidden="true">
        {parts.filter((p) => p.count > 0).map((p) => (
          <span key={p.key} className={`status-${p.key}`} style={{ flexGrow: p.count }} title={`${p.label}: ${p.count} (${share(p.count, total)})`} />
        ))}
      </div>
      <ul className="status-legend">
        {parts.map((p) => (
          <li key={p.key}>
            <span className={`swatch status-${p.key}`} aria-hidden="true" />
            <span className="status-name">{p.label}<small className="muted">{p.hint}</small></span>
            <strong>{p.count}</strong><span className="muted small status-share">{share(p.count, total)}</span>
          </li>
        ))}
      </ul>
    </>
  );
}

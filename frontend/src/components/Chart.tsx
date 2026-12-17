import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactElement } from "react";

import type { ChartSpec } from "../lib/analysis";
import { formatAxis, formatFull, labelEvery, nearestIndex, niceScale, project, shorten, visibleLabels } from "../lib/chart";

/** Hath se likhe SVG charts: bar (category), histogram, line. Ek hi series, is liye legend nahi; hover/focus par tooltip;
 *  "View as table" har chart ke saath. Rang `.chart` ke CSS tokens se aate hain (light/dark dono ke liye validated). */
const DEFAULT_W = 640; // chaurai naapne se pehle ki andaza; asli chaurai neeche ResizeObserver se aati hai
const BAR = 20; // bar ki motai (<= 24)
const R = 4; // data-end ka gol kona
const GAP = 2; // marks ke beech surface ka faasla

/** Ek taraf (end) se gol, baseline (x0) par seedha horizontal bar. */
function hBar(x0: number, x1: number, y: number, h: number): string {
  const dir = x1 >= x0 ? 1 : -1;
  const len = Math.abs(x1 - x0);
  if (len < 0.5) return "";
  const r = Math.min(R, len, h / 2);
  const e = x0 + dir * len;
  return `M${x0},${y} H${e - dir * r} A${r},${r} 0 0 ${dir === 1 ? 1 : 0} ${e},${y + r} V${y + h - r} A${r},${r} 0 0 ${dir === 1 ? 1 : 0} ${e - dir * r},${y + h} H${x0} Z`;
}

/** Vertical column: top gol, baseline (y0) par seedha. */
function vBar(x: number, w: number, y0: number, y1: number): string {
  const dir = y1 <= y0 ? -1 : 1;
  const len = Math.abs(y1 - y0);
  if (len < 0.5) return "";
  const r = Math.min(R, len, w / 2);
  const e = y0 + dir * len;
  return `M${x},${y0} V${e - dir * r} A${r},${r} 0 0 ${dir === -1 ? 1 : 0} ${x + r},${e} H${x + w - r} A${r},${r} 0 0 ${dir === -1 ? 1 : 0} ${x + w},${e - dir * r} V${y0} Z`;
}

export function Chart({ spec }: { spec: ChartSpec }) {
  const uid = useId();
  const [active, setActive] = useState<number | null>(null);
  const [table, setTable] = useState(false);
  // SVG ko container ki asli chaurai par banate hain (viewBox chhota kar ke nahi), taake phone par text 11-12px hi rahe.
  const plotRef = useRef<HTMLDivElement | null>(null);
  const [W, setW] = useState(DEFAULT_W);
  useEffect(() => {
    const el = plotRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver((entries) => {
      const w = Math.round(entries[0]?.contentRect.width ?? 0);
      if (w > 0) setW(Math.min(760, Math.max(260, w)));
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [table]);
  const compact = W < 440;
  const values = spec.data.map((d) => d.value);
  const scale = niceScale(Math.min(...values), Math.max(...values));
  const summary = `${spec.title}. ${spec.data.length} value${spec.data.length === 1 ? "" : "s"}, from ${formatFull(Math.min(...values))} to ${formatFull(Math.max(...values))}.`;

  let body: ReactElement;
  let tip: { x: number; y: number } | null = null; // viewBox ke andar tooltip ka thikana
  let height: number;

  if (spec.kind === "bar") {
    const rowH = 34;
    const top = 8;
    const left = compact ? 92 : 148;
    const right = compact ? 44 : 64;
    height = top + spec.data.length * rowH + 40;
    const plotW = W - left - right;
    const padL = scale.min < 0 ? 38 : 0; // negative bar ke tip ka label category naam par na chade
    const px = (v: number) => left + padL + project(v, scale, plotW - padL);
    const zero = px(0);
    body = (
      <>
        {scale.ticks.map((t) => (
          <g key={t}>
            <line className="chart-grid" x1={px(t)} x2={px(t)} y1={top} y2={height - 34} />
            <text className="chart-tick" x={px(t)} y={height - 18} textAnchor="middle">
              {formatAxis(t)}
            </text>
          </g>
        ))}
        <line className="chart-base" x1={zero} x2={zero} y1={top} y2={height - 34} />
        {spec.data.map((d, i) => {
          const y = top + i * rowH + (rowH - BAR) / 2;
          const x1 = px(d.value);
          const on = active === i;
          if (on) tip = { x: x1, y: y + BAR / 2 };
          return (
            <g key={i} className={`chart-mark${active !== null && !on ? " is-dim" : ""}`}>
              <text className="chart-cat" x={left - 10} y={y + BAR / 2 + 4} textAnchor="end">
                {shorten(d.label, compact ? 11 : 20)}
              </text>
              <path className="chart-fill" d={hBar(zero, x1, y, BAR)} />
              <text className="chart-value" x={d.value >= 0 ? x1 + 8 : x1 - 8} y={y + BAR / 2 + 4} textAnchor={d.value >= 0 ? "start" : "end"}>
                {formatAxis(d.value, 1_000_000)}
              </text>
              <rect
                className="chart-hit"
                x={0}
                y={top + i * rowH}
                width={W}
                height={rowH}
                tabIndex={0}
                role="img"
                aria-label={`${d.label}: ${formatFull(d.value)}`}
                onPointerEnter={() => setActive(i)}
                onPointerMove={() => setActive(i)}
                onPointerLeave={() => setActive(null)}
                onFocus={() => setActive(i)}
                onBlur={() => setActive(null)}
              />
            </g>
          );
        })}
        {spec.yLabel && (
          <text className="chart-axis-title" x={left + plotW / 2} y={height - 2} textAnchor="middle">
            {spec.yLabel}
          </text>
        )}
      </>
    );
  } else {
    const m = compact ? { l: 42, r: 14, t: 22, b: 54 } : { l: 52, r: 24, t: 22, b: 54 };
    height = 280;
    const plotW = W - m.l - m.r;
    const plotH = height - m.t - m.b;
    const py = (v: number) => m.t + project(v, scale, plotH, true);
    const n = spec.data.length;
    const slot = plotW / n;
    const base = py(0);
    const grid = (
      <>
        {scale.ticks.map((t) => (
          <g key={t}>
            <line className="chart-grid" x1={m.l} x2={W - m.r} y1={py(t)} y2={py(t)} />
            <text className="chart-tick" x={m.l - 8} y={py(t) + 4} textAnchor="end">
              {formatAxis(t)}
            </text>
          </g>
        ))}
        <line className="chart-base" x1={m.l} x2={W - m.r} y1={base} y2={base} />
        {spec.yLabel && (
          <text className="chart-axis-title" x={m.l - 8} y={m.t - 10} textAnchor="start">
            {spec.yLabel}
          </text>
        )}
      </>
    );
    const maxLen = Math.max(...spec.data.map((d) => d.label.length));
    const every = labelEvery(n, slot, Math.min(maxLen, 14) * 6.4 + 8);
    const shown = new Set(visibleLabels(n, every));
    const xAxisLabel = (i: number, cx: number) =>
      shown.has(i) ? (
        <text key={`x${i}`} className="chart-tick" x={cx} y={height - m.b + 20} textAnchor="middle">
          {shorten(spec.data[i]!.label, 14)}
        </text>
      ) : null;
    const xTitle = spec.xLabel && (
      <text className="chart-axis-title" x={m.l + plotW / 2} y={height - 6} textAnchor="middle">
        {spec.xLabel}
      </text>
    );

    if (spec.kind === "histogram") {
      const bw = Math.min(BAR + 4, slot - GAP * 2);
      body = (
        <>
          {grid}
          {spec.data.map((d, i) => {
            const cx = m.l + slot * i + slot / 2;
            const on = active === i;
            if (on) tip = { x: cx, y: py(d.value) };
            return (
              <g key={i} className={`chart-mark${active !== null && !on ? " is-dim" : ""}`}>
                <path className="chart-fill" d={vBar(cx - bw / 2, bw, base, py(d.value))} />
                <text className="chart-value" x={cx} y={py(d.value) - 6} textAnchor="middle">
                  {d.value > 0 ? formatAxis(d.value, 1_000_000) : ""}
                </text>
                {xAxisLabel(i, cx)}
                <rect
                  className="chart-hit"
                  x={m.l + slot * i}
                  y={m.t}
                  width={slot}
                  height={plotH + m.b - 10}
                  tabIndex={0}
                  role="img"
                  aria-label={`${d.label}: ${formatFull(d.value)}`}
                  onPointerEnter={() => setActive(i)}
                  onPointerMove={() => setActive(i)}
                  onPointerLeave={() => setActive(null)}
                  onFocus={() => setActive(i)}
                  onBlur={() => setActive(null)}
                />
              </g>
            );
          })}
          {xTitle}
        </>
      );
    } else {
      const xs = spec.data.map((_, i) => m.l + slot * i + slot / 2);
      const pts = spec.data.map((d, i) => `${xs[i]!.toFixed(1)},${py(d.value).toFixed(1)}`);
      const line = `M${pts.join(" L")}`;
      const area = `${line} L${xs[n - 1]!.toFixed(1)},${base.toFixed(1)} L${xs[0]!.toFixed(1)},${base.toFixed(1)} Z`;
      const last = n - 1;
      const showAll = n <= 24;
      if (active !== null) tip = { x: xs[active]!, y: py(spec.data[active]!.value) };
      const onKey = (e: KeyboardEvent<SVGRectElement>) => {
        const cur = active ?? 0;
        const next = e.key === "ArrowRight" ? Math.min(last, cur + 1) : e.key === "ArrowLeft" ? Math.max(0, cur - 1) : e.key === "Home" ? 0 : e.key === "End" ? last : null;
        if (next === null) return;
        e.preventDefault();
        setActive(next);
      };
      body = (
        <>
          {grid}
          <path className="chart-area" d={area} />
          <path className="chart-line" d={line} />
          {active !== null && <line className="chart-cross" x1={xs[active]} x2={xs[active]} y1={m.t} y2={base} />}
          {spec.data.map((d, i) =>
            showAll || i === last || i === active ? <circle key={i} className="chart-dot" cx={xs[i]} cy={py(d.value)} r={i === active ? 5 : 4} /> : null,
          )}
          <text className="chart-value" x={xs[last]} y={py(spec.data[last]!.value) - 10} textAnchor={n > 1 ? "end" : "middle"}>
            {formatAxis(spec.data[last]!.value, 1_000_000)}
          </text>
          {spec.data.map((_, i) => xAxisLabel(i, xs[i]!))}
          {xTitle}
          <rect
            className="chart-hit"
            x={m.l}
            y={m.t}
            width={plotW}
            height={plotH}
            tabIndex={0}
            role="img"
            aria-label={`${summary} Use the left and right arrow keys to move between points.`}
            onPointerMove={(e) => {
              const r = e.currentTarget.getBoundingClientRect();
              setActive(nearestIndex(((e.clientX - r.left) / r.width) * plotW + m.l, xs));
            }}
            onPointerLeave={() => setActive(null)}
            onKeyDown={onKey}
            onFocus={() => setActive((a) => a ?? last)}
            onBlur={() => setActive(null)}
          />
        </>
      );
    }
  }

  const point = active !== null ? spec.data[active] : undefined;
  const t = tip as { x: number; y: number } | null;
  return (
    <figure className="chart" aria-labelledby={`${uid}-t`}>
      <div className="chart-head">
        <h4 id={`${uid}-t`} className="chart-title">
          {spec.title}
        </h4>
        <button type="button" className="chart-toggle" aria-pressed={table} onClick={() => setTable((v) => !v)}>
          {table ? "View as chart" : "View as table"}
        </button>
      </div>
      {table ? (
        <div className="chart-table-wrap">
          <table className="chart-table">
            <thead>
              <tr>
                <th scope="col">{spec.xLabel || "Label"}</th>
                <th scope="col" className="num">
                  {spec.yLabel || "Value"}
                </th>
              </tr>
            </thead>
            <tbody>
              {spec.data.map((d, i) => (
                <tr key={i}>
                  <th scope="row">{d.label}</th>
                  <td className="num">{formatFull(d.value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="chart-plot" ref={plotRef}>
          <svg viewBox={`0 0 ${W} ${height}`} role="group" aria-label={summary} className="chart-svg">
            {body}
          </svg>
          {point && t && (
            <div className="chart-tip" role="status" style={{ left: `${(t.x / W) * 100}%`, top: `${(t.y / height) * 100}%` }}>
              <span className="chart-tip-label">{point.label}</span>
              <span className="chart-tip-value">
                {spec.yLabel ? `${spec.yLabel}: ` : ""}
                {formatFull(point.value)}
              </span>
            </div>
          )}
        </div>
      )}
    </figure>
  );
}

"use client";

import { useState, type KeyboardEvent, type PointerEvent } from "react";
import { formatCount, formatShortDate, niceTicks } from "../../lib/format";
import { useElementWidth } from "../../lib/useElementWidth";

export type TrendSeries = {
  key: string;
  label: string;
  color: string;
  values: number[];
  area?: boolean;
};

const HEIGHT = 240;
const M = { top: 14, right: 48, bottom: 28, left: 40 };

/** Line chart on one count axis, with a snapping crosshair and tooltip. */
export function TrendChart({ dates, series }: { dates: string[]; series: TrendSeries[] }) {
  const [ref, width] = useElementWidth<HTMLDivElement>();
  const [active, setActive] = useState<number | null>(null);

  const n = dates.length;
  const innerW = width - M.left - M.right;
  const innerH = HEIGHT - M.top - M.bottom;
  const max = Math.max(1, ...series.flatMap((s) => s.values));
  const ticks = niceTicks(max);
  const top = ticks[ticks.length - 1];

  const x = (index: number) => M.left + (n <= 1 ? innerW / 2 : (index / (n - 1)) * innerW);
  const y = (value: number) => M.top + innerH - (value / top) * innerH;

  const linePath = (values: number[]) =>
    values.map((value, index) => `${index ? "L" : "M"}${x(index).toFixed(1)},${y(value).toFixed(1)}`).join("");
  const areaPath = (values: number[]) =>
    `${linePath(values)}L${x(n - 1).toFixed(1)},${y(0)}L${x(0).toFixed(1)},${y(0)}Z`;

  const labelEvery = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(innerW / 90))));
  const xTicks = dates.map((_, index) => index).filter((index) => (n - 1 - index) % labelEvery === 0);

  // End labels: drop one rather than stack them when they would collide.
  const endLabels = series
    .map((s) => ({ s, value: s.values[n - 1] ?? 0, y: y(s.values[n - 1] ?? 0) }))
    .sort((a, b) => a.y - b.y)
    .filter((label, index, all) => index === 0 || label.y - all[index - 1].y >= 14);

  function onPointerMove(event: PointerEvent<SVGRectElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    const px = event.clientX - rect.left;
    const index = Math.round((px / rect.width) * (n - 1));
    setActive(Math.min(n - 1, Math.max(0, index)));
  }

  function onKeyDown(event: KeyboardEvent<SVGSVGElement>) {
    if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
      event.preventDefault();
      const step = event.key === "ArrowRight" ? 1 : -1;
      setActive((current) => Math.min(n - 1, Math.max(0, (current ?? n - 1) + step)));
    }
  }

  const tooltipLeft = active !== null ? x(active) : 0;
  const flip = tooltipLeft > width - 180;

  return (
    <div ref={ref} className="relative w-full">
      <svg
        width={width}
        height={HEIGHT}
        role="img"
        aria-label={`${series.map((s) => s.label).join(" and ")} per day. Use arrow keys to inspect values.`}
        tabIndex={0}
        onKeyDown={onKeyDown}
        onFocus={() => setActive((current) => current ?? n - 1)}
        onBlur={() => setActive(null)}
        className="block rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-accent"
      >
        {ticks.map((tick) => (
          <g key={tick}>
            <line
              x1={M.left}
              x2={width - M.right}
              y1={y(tick)}
              y2={y(tick)}
              stroke={tick === 0 ? "var(--color-axis)" : "var(--color-grid)"}
              strokeWidth="1"
              shapeRendering="crispEdges"
            />
            <text x={M.left - 8} y={y(tick)} dy="0.32em" textAnchor="end" className="tabular fill-ink-2 text-[11px]">
              {formatCount(tick)}
            </text>
          </g>
        ))}

        {xTicks.map((index) => (
          <text key={index} x={x(index)} y={HEIGHT - 8} textAnchor="middle" className="tabular fill-ink-2 text-[11px]">
            {formatShortDate(dates[index])}
          </text>
        ))}

        <g key={`${n}-${dates[0]}`}>
          {series.map((s) =>
            s.area ? (
              <path key={`${s.key}-area`} d={areaPath(s.values)} fill={s.color} opacity="0.1" className="animate-fade-in [animation-delay:300ms]" />
            ) : null,
          )}
          {series.map((s) => (
            <path
              key={s.key}
              d={linePath(s.values)}
              fill="none"
              stroke={s.color}
              strokeWidth="2"
              strokeLinejoin="round"
              strokeLinecap="round"
              pathLength={1}
              strokeDasharray="1"
              className="animate-draw"
            />
          ))}
          {endLabels.map(({ s, value, y: labelY }) => (
            <g key={`${s.key}-end`} className="animate-fade-in [animation-delay:900ms]">
              <circle cx={x(n - 1)} cy={labelY} r="4" fill={s.color} stroke="var(--color-surface)" strokeWidth="2" />
              <text x={x(n - 1) + 10} y={labelY} dy="0.32em" className="tabular fill-ink text-[11px] font-medium">
                {formatCount(value)}
              </text>
            </g>
          ))}
        </g>

        {active !== null ? (
          <g pointerEvents="none">
            <line x1={x(active)} x2={x(active)} y1={M.top} y2={y(0)} stroke="var(--color-axis)" strokeWidth="1" shapeRendering="crispEdges" />
            {series.map((s) => (
              <circle key={s.key} cx={x(active)} cy={y(s.values[active])} r="4" fill={s.color} stroke="var(--color-surface)" strokeWidth="2" />
            ))}
          </g>
        ) : null}

        <rect
          x={M.left}
          y={M.top}
          width={innerW}
          height={innerH}
          fill="transparent"
          onPointerMove={onPointerMove}
          onPointerLeave={() => setActive(null)}
        />
      </svg>

      {active !== null ? (
        <div
          className="pointer-events-none absolute top-2 z-10 min-w-36 rounded-xl border border-line bg-surface px-3 py-2 text-xs shadow-[0_8px_24px_rgb(0_0_0/0.16)]"
          style={{ left: tooltipLeft, transform: flip ? "translateX(calc(-100% - 12px))" : "translateX(12px)" }}
        >
          <p className="mb-1 text-ink-2">{formatShortDate(dates[active])}</p>
          {series.map((s) => (
            <p key={s.key} className="flex items-center gap-2">
              <span className="h-0.5 w-3 rounded-full" style={{ background: s.color }} aria-hidden="true" />
              <span className="tabular font-semibold text-ink">{formatCount(s.values[active])}</span>
              <span className="text-ink-2">{s.label}</span>
            </p>
          ))}
        </div>
      ) : null}
    </div>
  );
}

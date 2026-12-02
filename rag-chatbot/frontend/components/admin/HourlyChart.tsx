"use client";

import { useState } from "react";
import { formatCount, formatHour, niceTicks } from "../../lib/format";
import { useElementWidth } from "../../lib/useElementWidth";

const HEIGHT = 220;
const M = { top: 22, right: 8, bottom: 26, left: 40 };

/** Questions by hour of day: 24 thin columns, one series, peak labeled. */
export function HourlyChart({ values }: { values: number[] }) {
  const [ref, width] = useElementWidth<HTMLDivElement>();
  const [active, setActive] = useState<number | null>(null);

  const innerW = width - M.left - M.right;
  const innerH = HEIGHT - M.top - M.bottom;
  const ticks = niceTicks(Math.max(1, ...values));
  const top = ticks[ticks.length - 1];
  const band = innerW / values.length;
  const barW = Math.min(24, Math.max(4, band - 4));
  const peak = values.indexOf(Math.max(...values));

  const y = (value: number) => M.top + innerH - (value / top) * innerH;
  const base = y(0);

  /** Column with a 4px rounded data-end and a square baseline. */
  function column(index: number, value: number) {
    const x0 = M.left + index * band + (band - barW) / 2;
    const h = Math.max(0, base - y(value));
    const r = Math.min(4, h, barW / 2);
    return `M${x0},${base}V${base - h + r}Q${x0},${base - h} ${x0 + r},${base - h}H${x0 + barW - r}Q${x0 + barW},${base - h} ${x0 + barW},${base - h + r}V${base}Z`;
  }

  return (
    <div ref={ref} className="relative w-full">
      <svg width={width} height={HEIGHT} role="img" aria-label="Questions by hour of day" className="block">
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

        {values.map((value, index) => (
          <g key={index}>
            <path
              d={column(index, value)}
              fill="var(--color-series-1)"
              opacity={active === null || active === index ? 1 : 0.45}
              className="animate-grow-y transition-opacity duration-150"
              style={{
                transformOrigin: `0 ${base}px`,
                animationDelay: `${index * 18}ms`,
              }}
            />
            {index % 3 === 0 ? (
              <text
                x={M.left + index * band + band / 2}
                y={HEIGHT - 8}
                textAnchor="middle"
                className="fill-ink-2 text-[11px]"
              >
                {formatHour(index)}
              </text>
            ) : null}
            <rect
              x={M.left + index * band}
              y={M.top}
              width={band}
              height={innerH}
              fill="transparent"
              tabIndex={0}
              aria-label={`${formatHour(index)}: ${formatCount(value)} questions`}
              onPointerEnter={() => setActive(index)}
              onPointerLeave={() => setActive(null)}
              onFocus={() => setActive(index)}
              onBlur={() => setActive(null)}
              className="outline-none"
            />
          </g>
        ))}

        <text
          x={M.left + peak * band + band / 2}
          y={y(values[peak]) - 7}
          textAnchor="middle"
          className="tabular animate-fade-in fill-ink text-[11px] font-medium [animation-delay:700ms]"
          pointerEvents="none"
        >
          {formatCount(values[peak])}
        </text>
      </svg>

      {active !== null ? (
        <div
          className="pointer-events-none absolute z-10 -translate-x-1/2 rounded-xl border border-line bg-white px-3 py-2 text-xs shadow-[0_8px_24px_rgba(28,25,21,0.12)]"
          style={{
            left: Math.min(width - 60, Math.max(60, M.left + active * band + band / 2)),
            top: Math.max(0, y(values[active]) - 58),
          }}
        >
          <p className="tabular font-semibold text-ink">{formatCount(values[active])} questions</p>
          <p className="text-ink-2">
            {formatHour(active)}–{formatHour((active + 1) % 24)}
          </p>
        </div>
      ) : null}
    </div>
  );
}

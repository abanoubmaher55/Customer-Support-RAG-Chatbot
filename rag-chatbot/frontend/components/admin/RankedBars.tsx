"use client";

import { formatCount } from "../../lib/format";

type Row = { label: string; value: number; detail?: string };

/** Ranked horizontal bars, one series: label above, value at the bar tip. */
export function RankedBars({ rows, unit, max: maxOverride }: { rows: Row[]; unit: string; max?: number }) {
  const max = maxOverride ?? Math.max(1, ...rows.map((row) => row.value));

  return (
    <ol className="space-y-3">
      {rows.map((row, index) => {
        const share = row.value / max;
        return (
          <li
            key={row.label}
            className="group animate-fade-up"
            style={{ animationDelay: `${index * 45}ms` }}
            title={`${row.label}: ${formatCount(row.value)} ${unit}`}
          >
            <div className="flex items-baseline justify-between gap-3 text-sm">
              <span className="min-w-0 truncate text-ink">{row.label}</span>
              {row.detail ? <span className="shrink-0 text-xs text-muted">{row.detail}</span> : null}
            </div>
            <div className="mt-1.5 flex items-center gap-2">
              <div className="h-2.5 flex-1">
                <div
                  className="h-full origin-left animate-grow-x rounded-r-[4px] bg-series-1 transition-[filter] duration-150 group-hover:brightness-110"
                  style={{ width: `${Math.max(share * 100, 0.5)}%`, animationDelay: `${120 + index * 45}ms` }}
                />
              </div>
              <span className="tabular w-12 shrink-0 text-right text-xs font-medium text-ink">
                {formatCount(row.value)}
              </span>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

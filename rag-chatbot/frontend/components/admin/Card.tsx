"use client";

import { useState, type ReactNode } from "react";

type CardProps = {
  title: string;
  subtitle?: string;
  /** Optional table twin of the chart; adds a Chart/Table toggle. */
  table?: ReactNode;
  legend?: ReactNode;
  children: ReactNode;
  className?: string;
  delay?: number;
  dimmed?: boolean;
};

export function Card({ title, subtitle, table, legend, children, className = "", delay = 0, dimmed = false }: CardProps) {
  const [view, setView] = useState<"chart" | "table">("chart");

  return (
    <section
      className={`animate-fade-up rounded-3xl border border-line bg-white p-5 shadow-[0_1px_2px_rgba(28,25,21,0.04)] transition-opacity duration-300 ${
        dimmed ? "opacity-55" : ""
      } ${className}`}
      style={{ animationDelay: `${delay}ms` }}
    >
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-[15px] font-semibold tracking-tight text-ink">{title}</h2>
          {subtitle ? <p className="mt-0.5 text-sm text-ink-2">{subtitle}</p> : null}
        </div>
        {table ? (
          <div className="flex rounded-full bg-canvas p-0.5 text-xs" role="group" aria-label={`${title} view`}>
            {(["chart", "table"] as const).map((option) => (
              <button
                key={option}
                type="button"
                aria-pressed={view === option}
                onClick={() => setView(option)}
                className={`rounded-full px-2.5 py-1 capitalize transition-colors ${
                  view === option ? "bg-white text-ink shadow-sm" : "text-ink-2 hover:text-ink"
                }`}
              >
                {option}
              </button>
            ))}
          </div>
        ) : null}
      </header>
      {legend && view === "chart" ? <div className="mt-3">{legend}</div> : null}
      <div className="mt-4">{table && view === "table" ? <div className="animate-fade-in">{table}</div> : children}</div>
    </section>
  );
}

export function Legend({ items }: { items: { label: string; color: string; kind?: "line" | "rect" }[] }) {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-2">
      {items.map((item) => (
        <li key={item.label} className="flex items-center gap-1.5">
          <span
            aria-hidden="true"
            className={item.kind === "rect" ? "h-2.5 w-2.5 rounded-sm" : "h-0.5 w-3.5 rounded-full"}
            style={{ background: item.color }}
          />
          {item.label}
        </li>
      ))}
    </ul>
  );
}

export function DataTable({
  columns,
  rows,
}: {
  columns: { label: string; align?: "left" | "right" }[];
  rows: (string | number)[][];
}) {
  return (
    <div className="max-h-80 overflow-y-auto">
      <table className="w-full text-sm">
        <thead className="sticky top-0 bg-white">
          <tr className="border-b border-line text-xs text-ink-2">
            {columns.map((column) => (
              <th
                key={column.label}
                scope="col"
                className={`py-2 font-medium ${column.align === "right" ? "text-right" : "text-left"}`}
              >
                {column.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="tabular">
          {rows.map((row, rowIndex) => (
            <tr key={rowIndex} className="border-b border-line/60 last:border-0">
              {row.map((cell, cellIndex) => (
                <td
                  key={cellIndex}
                  className={`py-1.5 ${columns[cellIndex]?.align === "right" ? "text-right" : "text-left"}`}
                >
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

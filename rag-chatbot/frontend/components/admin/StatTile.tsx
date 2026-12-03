type StatTileProps = {
  label: string;
  value: string;
  note?: string;
  trend?: number[];
  delay?: number;
  dimmed?: boolean;
};

export function StatTile({ label, value, note, trend, delay = 0, dimmed = false }: StatTileProps) {
  return (
    <div
      className={`group animate-fade-up rounded-[28px] border border-line bg-surface p-5 transition-[border-color,opacity] duration-300 hover:border-line-strong ${
        dimmed ? "opacity-55" : ""
      }`}
      style={{ animationDelay: `${delay}ms` }}
    >
      <p className="text-sm text-ink-2">{label}</p>
      <div className="mt-2 flex items-end justify-between gap-3">
        <p key={value} className="animate-fade-in font-display text-[30px] font-bold leading-none tracking-tight text-ink">
          {value}
        </p>
        {trend && trend.length > 1 ? <Sparkline values={trend} /> : null}
      </div>
      {note ? <p className="mt-1.5 text-xs text-muted">{note}</p> : null}
    </div>
  );
}

function Sparkline({ values }: { values: number[] }) {
  const width = 88;
  const height = 28;
  const max = Math.max(...values, 1);
  const min = Math.min(...values, 0);
  const x = (index: number) => (index / (values.length - 1)) * (width - 4) + 2;
  const y = (value: number) => height - 3 - ((value - min) / (max - min || 1)) * (height - 6);
  const path = values.map((value, index) => `${index ? "L" : "M"}${x(index)},${y(value)}`).join("");
  const last = values.length - 1;

  return (
    <svg width={width} height={height} aria-hidden="true" className="shrink-0 overflow-visible">
      <path
        d={path}
        fill="none"
        stroke="var(--color-axis)"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
        pathLength={1}
        strokeDasharray="1"
        className="animate-draw"
      />
      <circle cx={x(last)} cy={y(values[last])} r="3" fill="var(--color-series-1)" stroke="var(--color-surface)" strokeWidth="2" />
    </svg>
  );
}

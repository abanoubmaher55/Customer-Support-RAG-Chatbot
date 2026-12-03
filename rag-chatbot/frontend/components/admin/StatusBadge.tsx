type Status = "good" | "warning" | "serious";

const STYLES: Record<Status, { dot: string; label: string }> = {
  good: { dot: "var(--color-good)", label: "text-ink" },
  warning: { dot: "var(--color-warning)", label: "text-ink" },
  serious: { dot: "var(--color-serious)", label: "text-ink" },
};

/** Status always carries an icon and a label, never color alone. */
export function StatusBadge({ status, label }: { status: Status; label: string }) {
  const style = STYLES[status];
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border border-line px-2 py-0.5 text-xs ${style.label}`}>
      <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
        <circle cx="6" cy="6" r="6" fill={style.dot} />
        {status === "good" ? (
          <path d="M3.5 6.2l1.6 1.6 3.4-3.6" stroke="var(--color-surface)" strokeWidth="1.4" fill="none" strokeLinecap="round" strokeLinejoin="round" />
        ) : (
          <path d="M6 3.2v3.3M6 8.6v.1" stroke={status === "warning" ? "#0b0b0b" : "#fff"} strokeWidth="1.5" strokeLinecap="round" />
        )}
      </svg>
      {label}
    </span>
  );
}

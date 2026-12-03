/** Brand mark: a speech bubble on a rounded teal tile. Shared by both views. */
export function LogoMark({
  size = 28,
  thinking = false,
  className = "",
}: {
  size?: number;
  /** Animates the dots inside the bubble, used while waiting for an answer. */
  thinking?: boolean;
  className?: string;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      aria-hidden="true"
      className={`shrink-0 ${className}`}
    >
      <rect width="24" height="24" rx="7" fill="var(--color-brand)" />
      <path
        d="M6 7.6A2.6 2.6 0 018.6 5h6.8A2.6 2.6 0 0118 7.6v4.8a2.6 2.6 0 01-2.6 2.6h-4.1l-3.4 2.9a.5.5 0 01-.8-.4V15A2.6 2.6 0 016 12.4z"
        fill="#fff"
      />
      {[9.4, 12, 14.6].map((cx, index) => (
        <circle
          key={cx}
          cx={cx}
          cy="10"
          r="1.05"
          fill="var(--color-brand)"
          className={thinking ? "animate-typing" : ""}
          style={thinking ? { animationDelay: `${index * 160}ms`, transformBox: "fill-box", transformOrigin: "center" } : undefined}
        />
      ))}
    </svg>
  );
}

export function Wordmark({ suffix }: { suffix?: string }) {
  return (
    <span className="text-[15px] font-semibold tracking-tight text-ink">
      RAG
      {suffix ? <span className="font-normal text-muted"> {suffix}</span> : null}
    </span>
  );
}

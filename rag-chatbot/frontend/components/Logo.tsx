import type { CSSProperties } from "react";

/*
 * Gradient X mark: a loss curve with two shrinking descent steps and an X at
 * the minimum ("X marks the best answer"). Curve and dots use the accent; the
 * X uses currentColor so it follows the theme's ink.
 */

type Dot = { cx: number; cy: number; r: number; mid: [number, number]; end: [number, number] };

// Offsets are in viewBox units: each dot slides down the curve to the X at (32, 52).
const DOTS: Dot[] = [
  { cx: 9.3, cy: 15.3, r: 5.6, mid: [6, 21], end: [22.7, 36.7] },
  { cx: 15.3, cy: 36.3, r: 4.2, mid: [7, 11], end: [16.7, 15.7] },
];

export function LogoMark({
  size = 32,
  thinking = false,
  className = "",
}: {
  size?: number;
  /** Dots descend the curve, used while waiting for an answer. */
  thinking?: boolean;
  className?: string;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      aria-hidden="true"
      className={`shrink-0 text-ink ${className}`}
    >
      <path
        d="M8 8C13 40 22 52 32 52C42 52 51 40 56 8"
        stroke="var(--color-accent)"
        strokeWidth="3.6"
        strokeLinecap="round"
      />
      {DOTS.map((dot, index) => (
        <circle
          key={dot.cx}
          cx={dot.cx}
          cy={dot.cy}
          r={dot.r}
          fill="var(--color-accent)"
          className={thinking ? "animate-descend" : undefined}
          style={
            thinking
              ? ({
                  "--mid-x": `${dot.mid[0]}px`,
                  "--mid-y": `${dot.mid[1]}px`,
                  "--end-x": `${dot.end[0]}px`,
                  "--end-y": `${dot.end[1]}px`,
                  animationDelay: `${index * 220}ms`,
                } as CSSProperties)
              : undefined
          }
        />
      ))}
      <path
        d="M25.5 45.5l13 13M38.5 45.5l-13 13"
        stroke="currentColor"
        strokeWidth="4.6"
        strokeLinecap="round"
      />
    </svg>
  );
}

/** "GRADIENT X" in Unbounded 800, with an optional muted section label after a divider. */
export function Wordmark({ size = 20, section }: { size?: number; section?: string }) {
  return (
    <span className="flex items-center gap-2.5">
      <span
        className="whitespace-nowrap font-display font-extrabold leading-none tracking-tight text-ink"
        style={{ fontSize: size }}
      >
        GRADIENT <span className="text-accent">X</span>
      </span>
      {section ? (
        <span className="whitespace-nowrap border-l border-line pl-2.5 text-[13px] text-muted">{section}</span>
      ) : null}
    </span>
  );
}

export function Lockup({ section, markSize = 34 }: { section?: string; markSize?: number }) {
  return (
    <span className="flex items-center gap-2.5">
      <LogoMark size={markSize} />
      <Wordmark section={section} />
    </span>
  );
}

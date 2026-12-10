import { LogoMark } from "./Logo";

const SIZES = {
  /** Whole viewport: session checks, opening a chat. */
  screen: { mark: 48, text: "text-[15px]", box: "h-dvh bg-bg" },
  /** A page section or panel. */
  panel: { mark: 40, text: "text-[15px]", box: "min-h-60 py-10" },
  /** A list or small region (sidebar, dialog). */
  compact: { mark: 30, text: "text-sm", box: "py-8" },
} as const;

/**
 * The one waiting state used across the site: the logo's dots descend the
 * loss curve toward the X, with a short label underneath.
 */
export function Loading({
  label,
  size = "panel",
  className = "",
}: {
  label: string;
  size?: keyof typeof SIZES;
  className?: string;
}) {
  const s = SIZES[size];
  return (
    <div
      role="status"
      aria-live="polite"
      className={`flex w-full animate-fade-in flex-col items-center justify-center gap-4 px-6 text-center ${s.box} ${className}`}
    >
      <LogoMark size={s.mark} thinking />
      <p className={`${s.text} text-muted`}>{label}</p>
    </div>
  );
}

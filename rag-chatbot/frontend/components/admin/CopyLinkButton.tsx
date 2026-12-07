"use client";

import { useEffect, useState } from "react";

/** Copies `url` to the clipboard and says so for a moment. */
export function CopyLinkButton({ url, label = "Copy chat link", compact = false }: { url: string; label?: string; compact?: boolean }) {
  const [state, setState] = useState<"idle" | "copied" | "failed">("idle");

  useEffect(() => {
    if (state === "idle") return;
    const timer = window.setTimeout(() => setState("idle"), 2000);
    return () => window.clearTimeout(timer);
  }, [state]);

  async function copy() {
    try {
      await navigator.clipboard.writeText(url);
      setState("copied");
    } catch {
      setState("failed");
    }
  }

  const text = state === "copied" ? "Copied" : state === "failed" ? "Copy failed" : label;

  return (
    <button
      type="button"
      onClick={() => void copy()}
      title={url}
      aria-label={state === "idle" ? `${label}: ${url}` : text}
      className={`inline-flex items-center gap-2 rounded-full border text-[13px] transition-colors duration-200 ${
        compact ? "h-8 px-3" : "h-10 px-4"
      } ${
        state === "copied"
          ? "border-accent text-ink"
          : state === "failed"
            ? "border-danger text-danger"
            : "border-line text-ink-2 hover:border-line-strong hover:text-ink"
      }`}
    >
      <span className={state === "copied" ? "text-accent" : ""}>{state === "copied" ? <CheckIcon /> : <LinkIcon />}</span>
      <span aria-live="polite">{text}</span>
    </button>
  );
}

function LinkIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true" className="block">
      <path d="M6.5 9.5l3-3M7 4.5l1-1a2.83 2.83 0 014 4l-1 1M9 11.5l-1 1a2.83 2.83 0 01-4-4l1-1" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true" className="block">
      <path d="M3.5 8.5l3 3 6-7" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

"use client";

import { useEffect, useId, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { usePresence } from "../../lib/usePresence";

type ModalProps = {
  open: boolean;
  title: string;
  description?: string;
  onClose: () => void;
  children: ReactNode;
  /** Blocks Escape and backdrop clicks, e.g. while saving. */
  locked?: boolean;
  width?: "md" | "lg";
};

/** A centred dialog with the app's enter/exit animations. Focus returns to the opener on close. */
export function Modal({ open, title, description, onClose, children, locked = false, width = "md" }: ModalProps) {
  const titleId = useId();
  const panelRef = useRef<HTMLDivElement>(null);
  const { mounted, closing } = usePresence(open);
  const closeRef = useRef(onClose);
  const lockedRef = useRef(locked);
  useEffect(() => {
    closeRef.current = onClose;
    lockedRef.current = locked;
  });

  // Runs once the panel is in the DOM: usePresence mounts it a render after `open` turns true.
  const shown = open && mounted;
  useEffect(() => {
    if (!shown) return;
    const previous = document.activeElement as HTMLElement | null;
    // Focus the first field, or the panel itself.
    const first = panelRef.current?.querySelector<HTMLElement>("input, textarea, select, button:not([data-close])");
    (first ?? panelRef.current)?.focus();

    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape" && !lockedRef.current) closeRef.current();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      previous?.focus?.();
    };
  }, [shown]);

  if (!mounted) return null;

  return createPortal(
    <div className="fixed inset-0 z-[60] flex items-center justify-center overflow-y-auto px-4 py-8">
      <button
        type="button"
        tabIndex={-1}
        aria-label="Close"
        onClick={locked ? undefined : onClose}
        className={`fixed inset-0 bg-scrim ${closing ? "animate-fade-out" : "animate-fade-in"}`}
      />
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        className={`relative my-auto w-full rounded-[28px] border border-line bg-surface p-6 outline-none ${
          width === "lg" ? "max-w-2xl" : "max-w-md"
        } ${closing ? "animate-dialog-out" : "animate-dialog-in"}`}
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id={titleId} className="font-display text-lg font-bold tracking-tight text-ink">
              {title}
            </h2>
            {description ? <p className="mt-1 text-sm text-ink-2">{description}</p> : null}
          </div>
          <button
            type="button"
            data-close
            onClick={onClose}
            disabled={locked}
            aria-label="Close"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-ink-2 transition-colors hover:bg-surface-2 hover:text-ink disabled:opacity-40"
          >
            <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
            </svg>
          </button>
        </div>
        <div className="mt-5">{children}</div>
      </div>
    </div>,
    document.body,
  );
}

export const FIELD_INPUT =
  "h-11 w-full rounded-full border border-line bg-surface-2 px-4 text-[15px] text-ink outline-none transition-colors placeholder:text-muted focus:border-accent focus:bg-surface aria-[invalid=true]:border-danger";

export function Field({
  label,
  htmlFor,
  hint,
  error,
  children,
}: {
  label: string;
  htmlFor: string;
  hint?: ReactNode;
  error?: string | null;
  children: ReactNode;
}) {
  return (
    <div>
      <label htmlFor={htmlFor} className="mb-1.5 block px-1 text-[13px] font-semibold text-ink-2">
        {label}
      </label>
      {children}
      {error ? (
        <p id={`${htmlFor}-error`} className="mt-1.5 px-1 text-xs text-danger">
          {error}
        </p>
      ) : hint ? (
        <p className="mt-1.5 px-1 text-xs text-muted">{hint}</p>
      ) : null}
    </div>
  );
}

export function PrimaryButton({ busy, busyLabel, children, disabled, type = "submit", onClick }: {
  busy?: boolean;
  busyLabel?: string;
  children: ReactNode;
  disabled?: boolean;
  type?: "submit" | "button";
  onClick?: () => void;
}) {
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled || busy}
      className="inline-flex h-11 items-center justify-center gap-2 rounded-full bg-accent px-5 text-sm font-semibold text-on-accent transition-all duration-200 hover:scale-[1.02] active:scale-[0.98] disabled:scale-100 disabled:bg-surface-2 disabled:text-muted"
    >
      {busy ? <span aria-hidden="true" className="h-3.5 w-3.5 animate-spin-slow rounded-full border-2 border-current border-t-transparent" /> : null}
      {busy && busyLabel ? busyLabel : children}
    </button>
  );
}

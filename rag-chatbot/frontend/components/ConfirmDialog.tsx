"use client";

import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { usePresence } from "../lib/usePresence";

type ConfirmDialogProps = {
  open: boolean;
  title: string;
  children: ReactNode;
  confirmLabel: string;
  /** Resolves to an error message to show, or null to close. */
  onConfirm: () => Promise<string | null>;
  onClose: () => void;
};

/** In-page confirmation for destructive actions (never window.confirm). */
export function ConfirmDialog({ open, title, children, confirmLabel, onConfirm, onClose }: ConfirmDialogProps) {
  const titleId = useId();
  const cancelRef = useRef<HTMLButtonElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { mounted, closing } = usePresence(open);
  // Parents pass inline callbacks; a ref keeps the effect below tied to `open` only.
  const onCloseRef = useRef(onClose);
  useEffect(() => {
    onCloseRef.current = onClose;
  });

  useEffect(() => {
    if (!open) return;
    setBusy(false);
    setError(null);
    const previous = document.activeElement as HTMLElement | null;
    cancelRef.current?.focus();

    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onCloseRef.current();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      previous?.focus?.();
    };
  }, [open]);

  if (!mounted) return null;

  async function confirm() {
    setBusy(true);
    setError(null);
    const message = await onConfirm();
    setBusy(false);
    if (message) setError(message);
    else onClose();
  }

  return createPortal(
    <div className="fixed inset-0 z-[60] flex items-center justify-center px-4">
      <button
        type="button"
        tabIndex={-1}
        aria-label="Cancel"
        onClick={busy ? undefined : onClose}
        className={`absolute inset-0 bg-scrim ${closing ? "animate-fade-out" : "animate-fade-in"}`}
      />
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className={`relative w-full max-w-md rounded-[28px] border border-line bg-surface p-6 ${
          closing ? "animate-dialog-out" : "animate-dialog-in"
        }`}
      >
        <span aria-hidden="true" className="mb-4 flex h-11 w-11 items-center justify-center rounded-full bg-danger-soft text-danger">
          <TrashIcon />
        </span>
        <h2 id={titleId} className="font-display text-lg font-bold tracking-tight text-ink">
          {title}
        </h2>
        <div className="mt-2 text-sm leading-6 text-ink-2">{children}</div>
        {error ? (
          <p role="alert" className="mt-3 animate-fade-up text-sm text-danger">
            {error}
          </p>
        ) : null}
        <div className="mt-6 flex flex-wrap justify-end gap-2">
          <button
            ref={cancelRef}
            type="button"
            onClick={onClose}
            disabled={busy}
            className="h-11 rounded-full border border-line px-5 text-sm font-semibold text-ink transition-colors hover:bg-surface-2 disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={confirm}
            disabled={busy}
            className="inline-flex h-11 items-center gap-2 rounded-full border-[1.5px] border-danger px-5 text-sm font-semibold text-danger transition-colors hover:bg-danger-soft disabled:opacity-60"
          >
            {busy ? <span aria-hidden="true" className="h-3.5 w-3.5 animate-spin-slow rounded-full border-2 border-current border-t-transparent" /> : null}
            {busy ? "Removing…" : confirmLabel}
          </button>
        </div>
      </div>
    </div>,
    document.body,
  );
}

export function TrashIcon({ size = 18 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" aria-hidden="true" className="block">
      <path
        d="M3 4.5h10M6.5 4.5V3h3v1.5M4.5 4.5l.6 8.1a1 1 0 001 .9h3.8a1 1 0 001-.9l.6-8.1"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

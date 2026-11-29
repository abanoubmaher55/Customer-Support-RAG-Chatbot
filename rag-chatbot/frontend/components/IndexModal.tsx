"use client";

import { useEffect, useId, useRef, useState } from "react";

type IndexModalProps = {
  open: boolean;
  onClose: () => void;
};

export function IndexModal({ open, onClose }: IndexModalProps) {
  const titleId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [fileNames, setFileNames] = useState<string[]>([]);

  useEffect(() => {
    if (!open) {
      setFileNames([]);
      return;
    }

    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        onClose();
      }
    }

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) {
    return null;
  }

  function rememberFiles(files: FileList | null) {
    if (!files) {
      return;
    }
    setFileNames(Array.from(files, (file) => file.name));
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center px-4">
      <button
        type="button"
        aria-label="Close dialog"
        className="absolute inset-0 bg-[#1c1915]/30"
        onClick={onClose}
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="relative w-full max-w-lg rounded-3xl border border-line bg-canvas p-6 shadow-[0_24px_80px_rgba(28,25,21,0.16)]"
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id={titleId} className="text-lg font-medium tracking-tight">
              Index documents
            </h2>
            <p className="mt-1 text-sm text-muted">
              Add files to the knowledge base.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="flex h-8 w-8 items-center justify-center rounded-full text-muted hover:bg-white"
          >
            <CloseIcon />
          </button>
        </div>

        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          onDragOver={(event) => event.preventDefault()}
          onDrop={(event) => {
            event.preventDefault();
            rememberFiles(event.dataTransfer.files);
          }}
          className="mt-5 flex min-h-40 w-full flex-col items-center justify-center rounded-2xl border border-dashed border-[#d8d4c8] bg-white px-6 py-8 text-center"
        >
          <span className="text-sm font-medium text-ink">Drop files here</span>
          <span className="mt-1 text-sm text-muted">or browse from your computer</span>
        </button>
        <input
          ref={inputRef}
          type="file"
          multiple
          className="sr-only"
          onChange={(event) => rememberFiles(event.target.files)}
        />

        {fileNames.length > 0 ? (
          <ul className="mt-4 space-y-2">
            {fileNames.map((name) => (
              <li
                key={name}
                className="truncate rounded-xl bg-white px-3 py-2 text-sm text-ink"
              >
                {name}
              </li>
            ))}
          </ul>
        ) : null}

        <div className="mt-6 flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-full px-4 py-2 text-sm text-ink hover:bg-white"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={fileNames.length === 0}
            className="rounded-full bg-ink px-4 py-2 text-sm text-white disabled:bg-line disabled:text-muted"
          >
            Index
          </button>
        </div>
      </div>
    </div>
  );
}

function CloseIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

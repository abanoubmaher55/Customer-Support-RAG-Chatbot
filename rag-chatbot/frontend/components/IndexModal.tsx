"use client";

import { useEffect, useId, useRef, useState } from "react";
import { ApiError, indexDocuments } from "../lib/api";
import { usePresence } from "../lib/usePresence";

type IndexModalProps = {
  open: boolean;
  onClose: () => void;
};

type UploadState =
  | { kind: "idle" }
  | { kind: "uploading" }
  | { kind: "done"; count: number }
  | { kind: "error"; message: string };

export function IndexModal({ open, onClose }: IndexModalProps) {
  const titleId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [dragging, setDragging] = useState(false);
  const [upload, setUpload] = useState<UploadState>({ kind: "idle" });
  const { mounted, closing } = usePresence(open);

  useEffect(() => {
    if (!open) {
      return;
    }

    setFiles([]);
    setUpload({ kind: "idle" });

    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        onClose();
      }
    }

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!mounted) {
    return null;
  }

  function rememberFiles(list: FileList | null) {
    if (!list || list.length === 0) {
      return;
    }
    setFiles(Array.from(list));
    setUpload({ kind: "idle" });
  }

  async function handleIndex() {
    if (files.length === 0 || upload.kind === "uploading") {
      return;
    }
    setUpload({ kind: "uploading" });
    try {
      const result = await indexDocuments(files);
      setUpload({ kind: "done", count: result.indexed_count });
    } catch (error) {
      setUpload({
        kind: "error",
        message: error instanceof ApiError ? error.message : "Indexing failed.",
      });
    }
  }

  const uploading = upload.kind === "uploading";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center px-4">
      <button
        type="button"
        aria-label="Close dialog"
        className={`absolute inset-0 bg-[#1c1915]/30 backdrop-blur-[2px] ${
          closing ? "animate-fade-out" : "animate-fade-in"
        }`}
        onClick={onClose}
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className={`relative w-full max-w-lg rounded-3xl border border-line bg-canvas p-6 shadow-[0_24px_80px_rgba(28,25,21,0.16)] ${
          closing ? "animate-dialog-out" : "animate-dialog-in"
        }`}
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id={titleId} className="text-lg font-medium tracking-tight">
              Index documents
            </h2>
            <p className="mt-1 text-sm text-muted">Add files to the knowledge base.</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="flex h-8 w-8 items-center justify-center rounded-full text-muted transition-all duration-200 hover:rotate-90 hover:bg-white hover:text-ink"
          >
            <CloseIcon />
          </button>
        </div>

        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          onDragOver={(event) => {
            event.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => {
            event.preventDefault();
            setDragging(false);
            rememberFiles(event.dataTransfer.files);
          }}
          className={`mt-5 flex min-h-40 w-full flex-col items-center justify-center rounded-2xl border border-dashed px-6 py-8 text-center transition-all duration-200 ${
            dragging
              ? "scale-[1.01] border-brand bg-brand-soft"
              : "border-[#d8d4c8] bg-white hover:border-[#bfb9aa]"
          }`}
        >
          <span
            aria-hidden="true"
            className={`mb-3 text-muted transition-transform duration-300 ${dragging ? "-translate-y-1 text-brand" : ""}`}
          >
            <UploadIcon />
          </span>
          <span className="text-sm font-medium text-ink">
            {dragging ? "Release to add" : "Drop files here"}
          </span>
          <span className="mt-1 text-sm text-muted">or browse from your computer</span>
        </button>
        <input
          ref={inputRef}
          type="file"
          multiple
          className="sr-only"
          onChange={(event) => rememberFiles(event.target.files)}
        />

        {files.length > 0 ? (
          <ul className="mt-4 max-h-40 space-y-2 overflow-y-auto">
            {files.map((file, index) => (
              <li
                key={`${file.name}-${index}`}
                className="flex animate-fade-up items-center justify-between gap-3 rounded-xl bg-white px-3 py-2 text-sm text-ink"
                style={{ animationDelay: `${index * 50}ms` }}
              >
                <span className="truncate">{file.name}</span>
                <span className="tabular shrink-0 text-xs text-muted">{formatBytes(file.size)}</span>
              </li>
            ))}
          </ul>
        ) : null}

        {upload.kind === "done" ? (
          <p role="status" className="mt-4 flex animate-fade-up items-center gap-2 text-sm text-good-ink">
            <CheckIcon />
            Indexed {upload.count} {upload.count === 1 ? "file" : "files"}.
          </p>
        ) : null}
        {upload.kind === "error" ? (
          <p role="alert" className="mt-4 animate-fade-up text-sm text-[#b3401f]">
            {upload.message}
          </p>
        ) : null}

        <div className="mt-6 flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-full px-4 py-2 text-sm text-ink transition-colors hover:bg-white"
          >
            {upload.kind === "done" ? "Close" : "Cancel"}
          </button>
          <button
            type="button"
            onClick={handleIndex}
            disabled={files.length === 0 || uploading || upload.kind === "done"}
            className="inline-flex items-center gap-2 rounded-full bg-ink px-4 py-2 text-sm text-white transition-all duration-200 active:scale-95 disabled:bg-line disabled:text-muted"
          >
            {uploading ? <Spinner /> : null}
            {uploading ? "Indexing…" : "Index"}
          </button>
        </div>
      </div>
    </div>
  );
}

function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function CloseIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

function UploadIcon() {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M12 15V4M12 4l-4 4M12 4l4 4M5 14v4a2 2 0 002 2h10a2 2 0 002-2v-4"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M3.5 8.5l3 3 6-7" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function Spinner() {
  return (
    <span
      aria-hidden="true"
      className="h-3.5 w-3.5 animate-spin-slow rounded-full border-2 border-white/40 border-t-white"
    />
  );
}

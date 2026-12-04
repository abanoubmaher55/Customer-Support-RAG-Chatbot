"use client";

import { useRef, useState } from "react";
import { formatBytes, formatCount } from "../../lib/format";
import type { IndexedDocument } from "../../lib/types";
import type { UploadItem } from "../../lib/useKnowledgeBase";
import { TrashIcon } from "../ConfirmDialog";

const ACCEPT = ".pdf,.txt,.md";

/** Dashed drop zone; click to browse, or drag files onto it. */
export function UploadDropzone({
  onFiles,
  className = "",
  title = "Add documents",
}: {
  onFiles: (files: File[]) => void;
  className?: string;
  title?: string;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  return (
    <label
      onDragOver={(event) => {
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(event) => {
        event.preventDefault();
        setDragging(false);
        onFiles(Array.from(event.dataTransfer.files));
      }}
      className={`group flex cursor-pointer flex-col items-center justify-center gap-1.5 rounded-[28px] border-[1.5px] border-dashed p-5 text-center transition-colors duration-200 focus-within:border-accent hover:border-accent hover:bg-accent-soft ${
        dragging ? "border-accent bg-accent-soft" : "border-line bg-surface"
      } ${className}`}
    >
      <input
        ref={inputRef}
        type="file"
        multiple
        accept={ACCEPT}
        className="sr-only"
        onChange={(event) => {
          onFiles(Array.from(event.target.files ?? []));
          event.target.value = "";
        }}
      />
      <span
        aria-hidden="true"
        className={`text-accent transition-transform duration-300 ${dragging ? "-translate-y-1" : "group-hover:-translate-y-0.5"}`}
      >
        <UploadIcon />
      </span>
      <strong className="font-display text-[15px] font-bold text-ink">{dragging ? "Release to add" : title}</strong>
      <span className="text-[13px] text-muted">Drop PDF, .txt or .md files, or browse</span>
    </label>
  );
}

export function UploadList({ items, onDismiss }: { items: UploadItem[]; onDismiss: (id: string) => void }) {
  if (items.length === 0) return null;
  return (
    <ul className="space-y-1.5" aria-label="Uploads">
      {items.map((item) => (
        <li
          key={item.id}
          className="flex animate-fade-up items-center gap-3 rounded-2xl bg-surface-2 px-3.5 py-2 text-sm"
          role={item.state === "error" ? "alert" : undefined}
        >
          <UploadStateIcon state={item.state} />
          <span className="min-w-0 flex-1">
            <span className="block truncate font-medium text-ink">{item.name}</span>
            <span className={`block text-xs ${item.state === "error" ? "text-danger" : "text-muted"}`}>
              {item.state === "queued" && `Waiting · ${formatBytes(item.size)}`}
              {item.state === "indexing" && "Reading, chunking and embedding…"}
              {item.state === "done" && "Indexed"}
              {item.state === "skipped" && item.message}
              {item.state === "error" && item.message}
            </span>
          </span>
          {item.state === "error" || item.state === "done" || item.state === "skipped" ? (
            <button
              type="button"
              onClick={() => onDismiss(item.id)}
              aria-label={`Dismiss ${item.name}`}
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-muted transition-colors hover:bg-surface hover:text-ink"
            >
              <CloseIcon />
            </button>
          ) : null}
        </li>
      ))}
    </ul>
  );
}

function UploadStateIcon({ state }: { state: UploadItem["state"] }) {
  if (state === "indexing" || state === "queued") {
    return (
      <span
        aria-hidden="true"
        className={`h-2.5 w-2.5 shrink-0 rounded-full border-2 border-accent ${state === "indexing" ? "animate-shimmer" : "opacity-50"}`}
      />
    );
  }
  if (state === "error") {
    return (
      <span aria-hidden="true" className="shrink-0 text-danger">
        <svg width="14" height="14" viewBox="0 0 16 16" fill="none" className="block">
          <path d="M8 2.5l6 10.5H2L8 2.5z" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
          <path d="M8 6.5v3M8 11.3v.2" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
        </svg>
      </span>
    );
  }
  return (
    <span aria-hidden="true" className="shrink-0 text-success">
      <svg width="14" height="14" viewBox="0 0 16 16" fill="none" className="block">
        <path d="M3.5 8.5l3 3 6-7" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </span>
  );
}

/** Indexed files with chunk counts; each row has a remove button. */
export function DocumentList({
  documents,
  removing,
  onRemove,
  emptyHint = "Nothing indexed yet. Add documents and they'll show up here.",
}: {
  documents: IndexedDocument[] | null;
  removing: string | null;
  onRemove: (doc: IndexedDocument) => void;
  emptyHint?: string;
}) {
  if (documents === null) {
    return (
      <ul className="space-y-2" aria-busy="true" aria-label="Loading documents">
        {[0, 1, 2].map((index) => (
          <li key={index} className="h-11 animate-pulse rounded-2xl bg-surface-2" />
        ))}
      </ul>
    );
  }

  if (documents.length === 0) {
    return <p className="animate-fade-in py-6 text-center text-sm text-muted">{emptyHint}</p>;
  }

  return (
    <ul className="divide-y divide-line">
      {documents.map((doc, index) => {
        const busy = removing === doc.filename;
        return (
          <li
            key={doc.filename}
            className={`flex animate-fade-up items-center gap-3 py-2.5 text-sm transition-opacity ${busy ? "opacity-50" : ""}`}
            style={{ animationDelay: `${Math.min(index, 8) * 35}ms` }}
          >
            <span
              aria-hidden="true"
              className={`h-2.5 w-2.5 shrink-0 rounded-full ${busy ? "border-2 border-accent bg-transparent" : "bg-ink"}`}
            />
            <span className="min-w-0 flex-1">
              <span className="block truncate text-ink" title={doc.filename}>
                {doc.filename}
              </span>
            </span>
            <span className="tabular shrink-0 text-muted">
              {busy ? (
                <span className="text-accent-text">removing…</span>
              ) : (
                <>
                  {formatCount(doc.chunks)} {doc.chunks === 1 ? "chunk" : "chunks"}
                  {doc.pages ? <span className="hidden sm:inline"> · {doc.pages} p.</span> : null}
                </>
              )}
            </span>
            <button
              type="button"
              onClick={() => onRemove(doc)}
              disabled={removing !== null}
              aria-label={`Remove ${doc.filename}`}
              title="Remove from knowledge base"
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-muted transition-colors hover:bg-danger-soft hover:text-danger disabled:pointer-events-none disabled:opacity-40"
            >
              <TrashIcon size={16} />
            </button>
          </li>
        );
      })}
    </ul>
  );
}

export function UploadIcon({ size = 30 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="block">
      <path d="M12 16V4M6 10l6-6 6 6M4 20h16" />
    </svg>
  );
}

export function CloseIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true" className="block">
      <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

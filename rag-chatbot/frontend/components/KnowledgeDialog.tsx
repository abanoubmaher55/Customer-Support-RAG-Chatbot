"use client";

import { useEffect, useId, useState } from "react";
import { formatCount } from "../lib/format";
import type { IndexedDocument } from "../lib/types";
import { useKnowledgeBase } from "../lib/useKnowledgeBase";
import { usePresence } from "../lib/usePresence";
import { ConfirmDialog } from "./ConfirmDialog";
import { CloseIcon, DocumentList, UploadDropzone, UploadList } from "./knowledge/KnowledgeParts";

/** Client-side knowledge base: add documents, see what's indexed, remove files. */
export function KnowledgeDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const titleId = useId();
  const kb = useKnowledgeBase({ enabled: open });
  const { mounted, closing } = usePresence(open);
  const [pendingRemoval, setPendingRemoval] = useState<IndexedDocument | null>(null);
  const [confirmClear, setConfirmClear] = useState(false);
  const confirming = pendingRemoval !== null || confirmClear;

  useEffect(() => {
    if (!open || confirming) return;
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose, confirming]);

  if (!mounted) return null;

  const docs = kb.documents;
  const busyUploading = kb.uploads.some((item) => item.state === "queued" || item.state === "indexing");

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center sm:items-center sm:px-4">
      <button
        type="button"
        tabIndex={-1}
        aria-label="Close knowledge base"
        className={`absolute inset-0 bg-scrim ${closing ? "animate-fade-out" : "animate-fade-in"}`}
        onClick={onClose}
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        inert={confirming}
        className={`relative flex max-h-[88dvh] w-full max-w-xl flex-col rounded-t-[28px] border border-line bg-bg sm:rounded-[32px] ${
          closing ? "animate-dialog-out" : "animate-dialog-in"
        }`}
      >
        <header className="flex items-start justify-between gap-4 px-6 pb-4 pt-6">
          <div>
            <h2 id={titleId} className="font-display text-xl font-bold tracking-tight text-ink">
              Knowledge base
            </h2>
            <p className="tabular mt-1 text-sm text-muted" aria-live="polite">
              {docs === null
                ? "Loading…"
                : `${formatCount(docs.length)} ${docs.length === 1 ? "document" : "documents"} · ${formatCount(kb.totalChunks)} chunks`}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="flex h-10 w-10 items-center justify-center rounded-full border border-line text-ink-2 transition-all duration-200 hover:rotate-90 hover:text-ink"
          >
            <CloseIcon />
          </button>
        </header>

        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 pb-2">
          <UploadDropzone onFiles={(files) => void kb.upload(files)} className="min-h-32" />
          <UploadList items={kb.uploads} onDismiss={kb.dismissUpload} />

          <section aria-labelledby={`${titleId}-docs`} className="rounded-[24px] border border-line bg-surface px-5 py-3">
            <div className="flex items-center justify-between gap-3 pt-1">
              <h3 id={`${titleId}-docs`} className="text-xs font-semibold uppercase tracking-[0.14em] text-muted">
                Indexed documents
              </h3>
              {kb.loading && docs !== null ? (
                <span aria-hidden="true" className="h-3 w-3 animate-spin-slow rounded-full border-2 border-line border-t-accent" />
              ) : null}
            </div>
            {kb.error ? (
              <div role="alert" className="mt-3 flex items-center justify-between gap-3 rounded-2xl bg-danger-soft px-4 py-3 text-sm text-danger">
                <span>{kb.error}</span>
                <button type="button" onClick={() => void kb.refresh()} className="shrink-0 font-semibold underline underline-offset-4">
                  Retry
                </button>
              </div>
            ) : null}
            <div className="mt-1">
              <DocumentList
                documents={kb.error && docs === null ? [] : docs}
                removing={kb.removing}
                onRemove={setPendingRemoval}
                emptyHint={kb.error ? "Can't show documents right now." : undefined}
              />
            </div>
          </section>
        </div>

        <footer className="flex flex-wrap items-center justify-between gap-3 px-6 pb-6 pt-4">
          <p className="text-xs text-muted">Removed files stop being used in answers right away.</p>
          <button
            type="button"
            onClick={() => setConfirmClear(true)}
            disabled={!docs || docs.length === 0 || busyUploading}
            className="h-10 rounded-full border-[1.5px] border-danger px-4 text-sm font-semibold text-danger transition-colors hover:bg-danger-soft disabled:border-line disabled:text-muted disabled:hover:bg-transparent"
          >
            Remove all
          </button>
        </footer>
      </div>

      <ConfirmDialog
        open={pendingRemoval !== null}
        title="Remove this document?"
        confirmLabel="Remove"
        onConfirm={() => kb.remove(pendingRemoval!.filename)}
        onClose={() => setPendingRemoval(null)}
      >
        {pendingRemoval ? (
          <p>
            <strong className="font-semibold text-ink">{pendingRemoval.filename}</strong> and its{" "}
            {formatCount(pendingRemoval.chunks)} {pendingRemoval.chunks === 1 ? "chunk" : "chunks"} will be deleted from
            the index. You can upload it again later.
          </p>
        ) : null}
      </ConfirmDialog>

      <ConfirmDialog
        open={confirmClear}
        title="Remove every document?"
        confirmLabel="Remove all"
        onConfirm={kb.clearAll}
        onClose={() => setConfirmClear(false)}
      >
        <p>
          This deletes all {formatCount(docs?.length ?? 0)} documents ({formatCount(kb.totalChunks)} chunks). Gradient X
          will have nothing to answer from until you add documents again.
        </p>
      </ConfirmDialog>
    </div>
  );
}

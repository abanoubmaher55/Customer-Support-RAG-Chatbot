"use client";

import Link from "next/link";
import { useState } from "react";
import { formatCount } from "../../lib/format";
import type { IndexedDocument } from "../../lib/types";
import { ConfirmDialog } from "../ConfirmDialog";
import { DocumentList, UploadDropzone, UploadList } from "../knowledge/KnowledgeParts";
import { useKnowledge } from "./KnowledgeProvider";

/** Big-number tile: accent fill for documents, inverted ink for chunks. */
export function CountTile({
  label,
  value,
  tone,
  href,
  delay = 0,
}: {
  label: string;
  value: number | null;
  tone: "accent" | "ink";
  href?: string;
  delay?: number;
}) {
  const colours = tone === "accent" ? "bg-accent text-on-accent" : "bg-ink text-bg";
  const body = (
    <>
      <span className="text-sm font-bold">{label}</span>
      <span key={value ?? "none"} className="tabular animate-fade-in font-display text-[46px] font-extrabold leading-none">
        {value === null ? "–" : formatCount(value)}
      </span>
    </>
  );
  const className = `flex min-h-[150px] animate-fade-up flex-col justify-between rounded-[28px] px-[22px] py-5 ${colours}`;

  return href ? (
    <Link href={href} className={`${className} transition-transform duration-200 hover:-translate-y-0.5`} style={{ animationDelay: `${delay}ms` }}>
      {body}
    </Link>
  ) : (
    <div className={className} style={{ animationDelay: `${delay}ms` }}>
      {body}
    </div>
  );
}

export function KnowledgeCounts({ linkTo }: { linkTo?: string }) {
  const kb = useKnowledge();
  const documents = kb.documents ? kb.documents.length : null;
  const chunks = kb.documents ? kb.totalChunks : null;
  return (
    <>
      <CountTile label="Documents" value={documents} tone="accent" href={linkTo} />
      <CountTile label="Chunks" value={chunks} tone="ink" href={linkTo} delay={60} />
    </>
  );
}

export function UploadTile({ className = "" }: { className?: string }) {
  const kb = useKnowledge();
  return (
    <div className={`flex animate-fade-up flex-col gap-3 [animation-delay:120ms] ${className}`}>
      <UploadDropzone onFiles={(files) => void kb.upload(files)} className="min-h-[150px] flex-1" />
      <UploadList items={kb.uploads} onDismiss={kb.dismissUpload} />
    </div>
  );
}

export function DocumentsTile({ className = "", limit }: { className?: string; limit?: number }) {
  const kb = useKnowledge();
  const [pending, setPending] = useState<IndexedDocument | null>(null);
  const shown = kb.documents && limit ? kb.documents.slice(0, limit) : kb.documents;
  const hidden = kb.documents && limit ? kb.documents.length - limit : 0;

  return (
    <section
      aria-label="Indexed documents"
      className={`animate-fade-up rounded-[28px] border border-line bg-surface px-[22px] py-5 [animation-delay:180ms] ${className}`}
    >
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-xs font-semibold uppercase tracking-[0.14em] text-muted">Indexed documents</h2>
        {kb.loading && kb.documents !== null ? (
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
          documents={kb.error && kb.documents === null ? [] : shown}
          removing={kb.removing}
          onRemove={setPending}
          emptyHint={kb.error ? "Can't show documents right now." : undefined}
        />
      </div>
      {hidden > 0 ? (
        <Link href="/admin/knowledge" className="group mt-3 inline-flex items-center gap-1 text-sm font-semibold text-accent-text">
          {hidden} more
          <span aria-hidden="true" className="transition-transform duration-200 group-hover:translate-x-1">
            →
          </span>
        </Link>
      ) : null}

      <ConfirmDialog
        open={pending !== null}
        title="Remove this document?"
        confirmLabel="Remove"
        onConfirm={() => kb.remove(pending!.filename)}
        onClose={() => setPending(null)}
      >
        {pending ? (
          <p>
            <strong className="font-semibold text-ink">{pending.filename}</strong> and its {formatCount(pending.chunks)}{" "}
            {pending.chunks === 1 ? "chunk" : "chunks"} will be deleted from the index. Customers stop getting answers
            from it right away.
          </p>
        ) : null}
      </ConfirmDialog>
    </section>
  );
}

export function ResetTile() {
  const kb = useKnowledge();
  const [open, setOpen] = useState(false);
  const empty = !kb.documents || kb.documents.length === 0;

  return (
    <div className="flex animate-fade-up flex-wrap items-center justify-between gap-3 rounded-[28px] border border-danger/45 bg-surface px-[22px] py-5 [animation-delay:240ms]">
      <p className="text-sm text-muted">
        <strong className="font-semibold text-ink">Reset the knowledge base.</strong> Deletes every chunk. Gradient X has
        nothing to answer from until you add documents again.
      </p>
      <button
        type="button"
        onClick={() => setOpen(true)}
        disabled={empty}
        className="h-11 rounded-full border-[1.5px] border-danger px-[18px] text-sm font-semibold text-danger transition-colors hover:bg-danger-soft disabled:border-line disabled:text-muted disabled:hover:bg-transparent"
      >
        Clear index
      </button>
      <ConfirmDialog open={open} title="Clear the whole index?" confirmLabel="Clear index" onConfirm={kb.clearAll} onClose={() => setOpen(false)}>
        <p>
          This deletes {formatCount(kb.documents?.length ?? 0)} documents and{" "}
          <strong className="font-semibold text-ink">{formatCount(kb.totalChunks)} chunks</strong>. It can&apos;t be
          undone.
        </p>
      </ConfirmDialog>
    </div>
  );
}

"use client";

import { formatDuration } from "../../lib/format";
import type { AdminConversationDetail, MessageResponse } from "../../lib/types";

const timeFormat = new Intl.DateTimeFormat("en", { dateStyle: "medium", timeStyle: "short" });

export function formatDateTime(iso: string) {
  return timeFormat.format(new Date(iso));
}

/** A whole customer thread, read-only, in the order it happened. */
export function ConversationThread({ conversation }: { conversation: AdminConversationDetail }) {
  return (
    <div className="flex flex-col gap-5">
      <header className="border-b border-line pb-4">
        <h2 className="font-display text-lg font-bold leading-snug tracking-tight text-ink">{conversation.title}</h2>
        <p className="mt-1 text-sm text-ink-2">
          {conversation.visitor_name} · {conversation.message_count} {conversation.message_count === 1 ? "message" : "messages"} · started{" "}
          {formatDateTime(conversation.created_at)}
        </p>
      </header>

      {conversation.messages.length === 0 ? (
        <p className="py-6 text-center text-sm text-muted">This conversation has no messages.</p>
      ) : (
        <ol className="flex flex-col gap-4">
          {conversation.messages.map((message) => (
            <li key={message.id}>{message.role === "user" ? <Question message={message} /> : <Answer message={message} />}</li>
          ))}
        </ol>
      )}
    </div>
  );
}

function Question({ message }: { message: MessageResponse }) {
  return (
    <div className="flex flex-col items-end gap-1">
      <p className="max-w-[85%] whitespace-pre-wrap rounded-[20px] bg-surface-2 px-4 py-2.5 text-[15px] leading-6 text-ink">
        {message.content}
      </p>
      <time dateTime={message.created_at} className="px-2 text-xs text-muted">
        Customer · {formatDateTime(message.created_at)}
      </time>
    </div>
  );
}

function Answer({ message }: { message: MessageResponse }) {
  const sources = message.sources;
  return (
    <article className="rounded-[22px] border border-line px-4 py-3.5">
      <p className="whitespace-pre-wrap text-[15px] leading-[1.6] text-ink">{message.content}</p>

      {sources.length > 0 ? (
        <ul className="mt-3 flex flex-wrap gap-1.5" aria-label="Sources">
          {sources.map((source, index) => (
            <li
              key={`${source.filename}-${source.page ?? "x"}-${index}`}
              title={source.snippet}
              className="inline-flex max-w-full items-center gap-1.5 rounded-full bg-surface-2 px-2.5 py-1 text-xs text-ink-2"
            >
              <span className="inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-accent px-1 text-[10px] font-extrabold text-on-accent">
                {index + 1}
              </span>
              <span className="truncate">
                {source.filename}
                {source.page !== null ? ` · p. ${source.page}` : ""}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-2 text-xs text-muted">No document matched this question.</p>
      )}

      <footer className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
        <span>Assistant · {formatDateTime(message.created_at)}</span>
        {message.response_ms !== null ? <span className="tabular">{formatDuration(message.response_ms)}</span> : null}
        {message.feedback === "up" ? (
          <span className="rounded-full border border-line px-2 py-0.5 text-ink">👍 Helpful</span>
        ) : message.feedback === "down" ? (
          <span className="rounded-full border border-line px-2 py-0.5 text-ink">👎 Not quite</span>
        ) : null}
      </footer>
    </article>
  );
}

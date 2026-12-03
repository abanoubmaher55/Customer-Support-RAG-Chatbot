"use client";

import { useState } from "react";
import type { Source } from "../lib/types";
import { LogoMark } from "./Logo";

export type ChatRole = "user" | "assistant";

export type ChatMessage = {
  id: string;
  role: ChatRole;
  content: string;
  sources?: Source[];
  isError?: boolean;
};

export function MessageBubble({
  message,
  onRetry,
}: {
  message: ChatMessage;
  onRetry?: () => void;
}) {
  const isUser = message.role === "user";

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[80%] origin-bottom-right animate-bubble-in whitespace-pre-wrap rounded-[22px] bg-user px-4 py-2.5 text-[15px] leading-6 text-ink">
          {message.content}
        </div>
      </div>
    );
  }

  return (
    <div className="flex justify-start gap-3">
      <AssistantMark />
      <div className="min-w-0 max-w-[85%] animate-fade-up">
        {message.isError ? (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-2xl border border-[#f3d2c3] bg-[#fff6f1] px-4 py-3 text-[14px] leading-6 text-ink"
          >
            <WarningIcon />
            <div>
              <p>{message.content}</p>
              {onRetry ? (
                <button
                  type="button"
                  onClick={onRetry}
                  className="mt-1 text-sm font-medium text-ink underline decoration-line underline-offset-4 transition-colors hover:decoration-ink"
                >
                  Try again
                </button>
              ) : null}
            </div>
          </div>
        ) : (
          <div className="whitespace-pre-wrap px-1 py-1 text-[15px] leading-7 text-ink">
            {message.content}
          </div>
        )}
        {message.sources && message.sources.length > 0 ? (
          <SourceList sources={message.sources} />
        ) : null}
      </div>
    </div>
  );
}

function SourceList({ sources }: { sources: Source[] }) {
  const [open, setOpen] = useState(false);

  return (
    <div className="mt-2 px-1">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
        className="inline-flex items-center gap-1.5 rounded-full border border-line bg-white px-3 py-1 text-xs font-medium text-ink-2 transition-colors hover:border-[#d8d4c8] hover:text-ink"
      >
        <span
          className={`inline-block transition-transform duration-200 ${open ? "rotate-90" : ""}`}
          aria-hidden="true"
        >
          ›
        </span>
        {sources.length} {sources.length === 1 ? "source" : "sources"}
      </button>
      <div
        className={`grid transition-[grid-template-rows,opacity] duration-300 ease-out ${
          open ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0"
        }`}
      >
        <ul className="min-h-0 space-y-2 overflow-hidden">
          {sources.map((source, index) => (
            <li
              key={`${source.filename}-${source.page ?? "x"}-${index}`}
              className="first:mt-2 rounded-xl border border-line bg-white px-3 py-2"
            >
              <p className="text-xs font-medium text-ink">
                {source.filename}
                {source.page !== null ? (
                  <span className="font-normal text-muted"> · page {source.page}</span>
                ) : null}
              </p>
              <p className="mt-1 line-clamp-3 text-xs leading-5 text-ink-2">{source.snippet}</p>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

export function TypingIndicator() {
  return (
    <div className="flex justify-start gap-3" role="status" aria-label="Assistant is typing">
      <AssistantMark thinking />
      <div className="flex h-8 animate-fade-in items-center gap-1.5 px-1">
        {[0, 1, 2].map((dot) => (
          <span
            key={dot}
            className="h-2 w-2 animate-typing rounded-full bg-muted"
            style={{ animationDelay: `${dot * 160}ms` }}
          />
        ))}
      </div>
    </div>
  );
}

export function AssistantMark({ thinking = false }: { thinking?: boolean }) {
  return (
    <span aria-hidden="true" className="mt-0.5 shrink-0 animate-fade-in">
      <LogoMark size={28} thinking={thinking} />
    </span>
  );
}

function WarningIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true" className="mt-1 shrink-0 text-[#c2512a]">
      <path d="M8 2.5l6 10.5H2L8 2.5z" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />
      <path d="M8 6.5v3M8 11.3v.2" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

"use client";

import { FormEvent, useState } from "react";
import { IndexModal } from "./IndexModal";
import { MessageBubble, type ChatMessage } from "./MessageBubble";

export function ChatPanel() {
  const [messages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [indexOpen, setIndexOpen] = useState(false);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
  }

  return (
    <div className="flex h-dvh flex-col bg-canvas text-ink">
      <header className="flex h-14 shrink-0 items-center px-5">
        <span className="text-[15px] font-medium tracking-tight">RAG</span>
      </header>

      <main className="min-h-0 flex-1 overflow-y-auto">
        {messages.length === 0 ? (
          <div className="flex h-full items-center justify-center px-6">
            <h1 className="text-center font-serif text-[2rem] font-normal tracking-tight text-ink sm:text-4xl">
              How can I help you today?
            </h1>
          </div>
        ) : (
          <div className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-4 py-8">
            {messages.map((message) => (
              <MessageBubble key={message.id} message={message} />
            ))}
          </div>
        )}
      </main>

      <div className="shrink-0 px-4 pb-6 pt-2">
        <form onSubmit={handleSubmit} className="mx-auto w-full max-w-3xl">
          <div className="rounded-[28px] border border-line bg-white shadow-[0_1px_2px_rgba(28,25,21,0.04)]">
            <label htmlFor="composer" className="sr-only">
              Message
            </label>
            <textarea
              id="composer"
              rows={2}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              placeholder="How can I help you today?"
              className="max-h-48 w-full resize-none bg-transparent px-5 pt-4 pb-2 text-[16px] leading-6 text-ink outline-none placeholder:text-muted"
            />
            <div className="flex items-center justify-end px-3 pb-3">
              <button
                type="submit"
                aria-label="Send message"
                disabled={draft.trim().length === 0}
                className="flex h-8 w-8 items-center justify-center rounded-full bg-ink text-white disabled:bg-line disabled:text-muted"
              >
                <ArrowUpIcon />
              </button>
            </div>
          </div>

          <div className="mt-3 flex justify-center">
            <button
              type="button"
              onClick={() => setIndexOpen(true)}
              className="inline-flex items-center gap-2 rounded-full border border-line bg-white px-4 py-2.5 text-sm font-medium text-ink shadow-[0_1px_2px_rgba(28,25,21,0.04)] hover:bg-[#fffdf8]"
            >
              <PlusIcon />
              Index documents
            </button>
          </div>
        </form>
      </div>

      <IndexModal open={indexOpen} onClose={() => setIndexOpen(false)} />
    </div>
  );
}

function ArrowUpIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path
        d="M8 12.5V3.5M8 3.5L4 7.5M8 3.5l4 4"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function PlusIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M8 3.5v9M3.5 8h9" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
}

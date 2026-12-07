"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { ConversationThread } from "../../../components/admin/ConversationThread";
import { ApiError, getAdminConversation, listAdminConversations } from "../../../lib/api";
import { formatRelative } from "../../../lib/format";
import type { AdminConversationDetail, AdminConversationListResponse } from "../../../lib/types";

const PAGE_SIZE = 20;

type Load<T> = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; data: T };

function errorText(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function ConversationsPage() {
  // useSearchParams needs a Suspense boundary so the rest of the page can prerender.
  return (
    <Suspense fallback={<PanelsSkeleton />}>
      <Conversations />
    </Suspense>
  );
}

function Conversations() {
  const router = useRouter();
  const pathname = usePathname();
  const selectedId = useSearchParams().get("id");

  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [list, setList] = useState<Load<AdminConversationListResponse>>({ status: "loading" });
  const [listAttempt, setListAttempt] = useState(0);
  const [detail, setDetail] = useState<Load<AdminConversationDetail> | null>(null);
  const [detailAttempt, setDetailAttempt] = useState(0);

  // Search a moment after typing stops, from the first page.
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setSearch(query.trim());
      setPage(1);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [query]);

  useEffect(() => {
    const controller = new AbortController();
    // Keep the old rows on screen while the next page or search loads.
    setList((current) => (current.status === "ready" ? current : { status: "loading" }));
    listAdminConversations({ page, limit: PAGE_SIZE, search }, controller.signal)
      .then((data) => setList({ status: "ready", data }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setList({ status: "error", message: errorText(error, "Conversations couldn't be loaded.") });
      });
    return () => controller.abort();
  }, [page, search, listAttempt]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    const controller = new AbortController();
    setDetail({ status: "loading" });
    getAdminConversation(selectedId, controller.signal)
      .then((data) => setDetail({ status: "ready", data }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        const message =
          error instanceof ApiError && (error.status === 404 || error.status === 422)
            ? "This conversation doesn't exist, or the customer deleted it."
            : errorText(error, "This conversation couldn't be loaded.");
        setDetail({ status: "error", message });
      });
    return () => controller.abort();
  }, [selectedId, detailAttempt]);

  function select(id: string | null) {
    router.replace(id ? `${pathname}?id=${encodeURIComponent(id)}` : pathname, { scroll: false });
  }

  const totalPages = list.status === "ready" ? Math.max(1, Math.ceil(list.data.total / list.data.limit)) : 1;

  return (
    <div className="grid gap-4 lg:h-[calc(100dvh-13rem)] lg:min-h-[480px] lg:grid-cols-[minmax(300px,380px)_1fr]">
      {/* List: hidden on small screens while a conversation is open. */}
      <section
        aria-label="Conversations"
        className={`flex min-h-0 animate-fade-up flex-col rounded-[28px] border border-line bg-surface ${selectedId ? "max-lg:hidden" : ""}`}
      >
        <div className="border-b border-line p-4">
          <label className="relative block">
            <span className="sr-only">Search conversations</span>
            <SearchIcon />
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search titles, messages or visitors"
              className="h-10 w-full rounded-full border border-transparent bg-surface-2 pl-9 pr-4 text-sm text-ink outline-none transition-colors placeholder:text-muted focus:border-accent focus:bg-surface"
            />
          </label>
          {list.status === "ready" ? (
            <p className="mt-2 px-1 text-xs text-muted" aria-live="polite">
              {list.data.total} {list.data.total === 1 ? "conversation" : "conversations"}
              {search ? ` matching “${search}”` : ""}
            </p>
          ) : null}
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto p-2 max-lg:max-h-[65vh]">
          {list.status === "loading" ? (
            <ListSkeleton />
          ) : list.status === "error" ? (
            <div className="px-3 py-8 text-center text-sm text-ink-2">
              <p role="alert">{list.message}</p>
              <button type="button" onClick={() => setListAttempt((n) => n + 1)} className="mt-2 font-semibold text-accent-text underline underline-offset-4">
                Try again
              </button>
            </div>
          ) : list.data.conversations.length === 0 ? (
            <p className="px-3 py-8 text-center text-sm leading-6 text-muted">
              {search ? "No conversations match that search." : "No customer conversations yet. They appear here as soon as someone uses the chat link."}
            </p>
          ) : (
            <ul className="space-y-0.5">
              {list.data.conversations.map((conversation) => {
                const active = conversation.id === selectedId;
                return (
                  <li key={conversation.id}>
                    <button
                      type="button"
                      onClick={() => select(conversation.id)}
                      aria-current={active ? "true" : undefined}
                      className={`w-full rounded-[18px] px-3 py-2.5 text-left transition-colors duration-200 ${
                        active ? "bg-surface-2 ring-1 ring-line-strong" : "hover:bg-surface-2"
                      }`}
                    >
                      <span className="flex items-baseline justify-between gap-3">
                        <span className={`min-w-0 truncate text-sm ${active ? "font-semibold text-ink" : "text-ink"}`}>{conversation.title}</span>
                        <time dateTime={conversation.updated_at} className="shrink-0 text-xs text-muted">
                          {formatRelative(conversation.updated_at)}
                        </time>
                      </span>
                      <span className="mt-0.5 flex justify-between gap-3 text-xs text-ink-2">
                        <span className="min-w-0 truncate">{conversation.visitor_name}</span>
                        <span className="tabular shrink-0">
                          {conversation.message_count} {conversation.message_count === 1 ? "message" : "messages"}
                        </span>
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        {list.status === "ready" && totalPages > 1 ? (
          <nav aria-label="Conversation pages" className="flex items-center justify-between gap-2 border-t border-line px-4 py-3 text-xs text-ink-2">
            <PageButton disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
              Previous
            </PageButton>
            <span className="tabular">
              Page {page} of {totalPages}
            </span>
            <PageButton disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>
              Next
            </PageButton>
          </nav>
        ) : null}
      </section>

      {/* Thread. */}
      <section
        aria-label="Conversation"
        className={`min-h-0 animate-fade-up overflow-y-auto rounded-[28px] border border-line bg-surface p-5 [animation-delay:80ms] sm:px-6 ${
          selectedId ? "" : "max-lg:hidden"
        }`}
      >
        {selectedId ? (
          <button
            type="button"
            onClick={() => select(null)}
            className="mb-4 inline-flex h-9 items-center gap-1.5 rounded-full border border-line px-3 text-[13px] text-ink-2 transition-colors hover:border-line-strong hover:text-ink lg:hidden"
          >
            <span aria-hidden="true">←</span> All conversations
          </button>
        ) : null}

        {detail === null ? (
          <div className="flex h-full min-h-60 items-center justify-center text-center text-sm text-muted">
            Choose a conversation to read the whole thread.
          </div>
        ) : detail.status === "loading" ? (
          <ThreadSkeleton />
        ) : detail.status === "error" ? (
          <div className="flex h-full min-h-60 flex-col items-center justify-center gap-2 text-center text-sm text-ink-2">
            <p role="alert">{detail.message}</p>
            <button type="button" onClick={() => setDetailAttempt((n) => n + 1)} className="font-semibold text-accent-text underline underline-offset-4">
              Try again
            </button>
          </div>
        ) : (
          <div key={detail.data.id} className="animate-fade-in">
            <ConversationThread conversation={detail.data} />
          </div>
        )}
      </section>
    </div>
  );
}

function PageButton({ disabled, onClick, children }: { disabled: boolean; onClick: () => void; children: string }) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className="h-8 rounded-full border border-line px-3 text-ink-2 transition-colors hover:border-line-strong hover:text-ink disabled:opacity-40 disabled:hover:border-line disabled:hover:text-ink-2"
    >
      {children}
    </button>
  );
}

function ListSkeleton() {
  return (
    <div className="space-y-2 p-1" aria-busy="true" aria-label="Loading conversations">
      {[0, 1, 2, 3, 4].map((index) => (
        <div key={index} className="h-14 animate-pulse rounded-[18px] bg-surface-2" />
      ))}
    </div>
  );
}

function ThreadSkeleton() {
  return (
    <div className="space-y-4" aria-busy="true" aria-label="Loading conversation">
      <div className="h-6 w-2/3 animate-pulse rounded-full bg-surface-2" />
      <div className="ml-auto h-12 w-1/2 animate-pulse rounded-[20px] bg-surface-2" />
      <div className="h-24 animate-pulse rounded-[22px] bg-surface-2" />
    </div>
  );
}

function PanelsSkeleton() {
  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(300px,380px)_1fr]">
      <div className="h-96 animate-pulse rounded-[28px] border border-line bg-surface" />
      <div className="h-96 animate-pulse rounded-[28px] border border-line bg-surface max-lg:hidden" />
    </div>
  );
}

function SearchIcon() {
  return (
    <svg
      width="14"
      height="14"
      viewBox="0 0 16 16"
      fill="none"
      aria-hidden="true"
      className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-muted"
    >
      <circle cx="7" cy="7" r="4.5" stroke="currentColor" strokeWidth="1.5" />
      <path d="M10.5 10.5L13.5 13.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

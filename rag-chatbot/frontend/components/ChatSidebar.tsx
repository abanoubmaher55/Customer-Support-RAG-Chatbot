"use client";

import { useState } from "react";
import { groupConversations, type Conversation } from "../lib/chatHistory";
import { TrashIcon } from "./ConfirmDialog";

export type HistoryStatus = "loading" | "ready" | "error";

type ChatSidebarProps = {
  conversations: Conversation[];
  /** Whether the previous chats have come back from the server. */
  status: HistoryStatus;
  onRetryLoad: () => void;
  activeId: string | null;
  pendingId: string | null;
  onSelect: (id: string) => void;
  onNewChat: () => void;
  onDelete: (id: string) => void;
  onClose?: () => void;
};

export function ChatSidebar({
  conversations,
  status,
  onRetryLoad,
  activeId,
  pendingId,
  onSelect,
  onNewChat,
  onDelete,
  onClose,
}: ChatSidebarProps) {
  const [query, setQuery] = useState("");
  const needle = query.trim().toLowerCase();
  const filtered = needle
    ? conversations.filter((conversation) => conversation.title.toLowerCase().includes(needle))
    : conversations;
  const groups = groupConversations(filtered);

  return (
    <div className="flex h-full w-72 flex-col bg-bg">
      <div className="flex h-14 shrink-0 items-center justify-between px-4">
        <h2 className="text-xs font-semibold uppercase tracking-[0.14em] text-muted">Previous chats</h2>
        {onClose ? (
          <button
            type="button"
            onClick={onClose}
            aria-label="Hide chat history"
            className="flex h-9 w-9 items-center justify-center rounded-full text-ink-2 transition-colors hover:bg-surface-2 hover:text-ink"
          >
            <PanelIcon />
          </button>
        ) : null}
      </div>

      <div className="space-y-2 px-3">
        <button
          type="button"
          onClick={onNewChat}
          className="group flex h-11 w-full items-center gap-2 rounded-full border border-line bg-surface px-4 text-sm font-semibold text-ink transition-colors duration-200 hover:border-accent"
        >
          <span className="text-accent transition-transform duration-300 group-hover:rotate-90">
            <PlusIcon />
          </span>
          New question
        </button>
        {conversations.length > 0 ? (
          <label className="relative block">
            <span className="sr-only">Search chats</span>
            <SearchIcon />
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search chats"
              className="h-10 w-full rounded-full border border-transparent bg-surface-2 pl-9 pr-4 text-sm text-ink outline-none transition-colors placeholder:text-muted focus:border-accent focus:bg-surface"
            />
          </label>
        ) : null}
      </div>

      <nav aria-label="Previous chats" className="mt-3 min-h-0 flex-1 overflow-y-auto px-3 pb-4">
        {conversations.length === 0 && status === "loading" ? (
          <p role="status" className="animate-shimmer px-2 py-6 text-center text-sm text-muted">
            Loading your chats…
          </p>
        ) : conversations.length === 0 && status === "error" ? (
          <div className="animate-fade-in px-2 py-6 text-center text-sm leading-6 text-muted">
            <p role="alert">Your previous chats couldn&apos;t be loaded.</p>
            <button type="button" onClick={onRetryLoad} className="mt-2 font-semibold text-accent underline-offset-4 hover:underline">
              Try again
            </button>
          </div>
        ) : conversations.length === 0 ? (
          <p className="animate-fade-in px-2 py-6 text-center text-sm leading-6 text-muted">
            Your previous chats will appear here.
          </p>
        ) : groups.length === 0 ? (
          <p className="animate-fade-in px-2 py-6 text-center text-sm text-muted">No chats match “{query}”.</p>
        ) : (
          groups.map((group) => (
            <div key={group.label} className="mb-4">
              <h3 className="px-3 pb-1 text-xs font-medium text-muted">{group.label}</h3>
              <ul className="space-y-0.5">
                {group.items.map((conversation, index) => (
                  <ConversationItem
                    key={conversation.id}
                    conversation={conversation}
                    active={conversation.id === activeId}
                    pending={conversation.id === pendingId}
                    delay={index * 30}
                    onSelect={() => onSelect(conversation.id)}
                    onDelete={() => onDelete(conversation.id)}
                  />
                ))}
              </ul>
            </div>
          ))
        )}
      </nav>
    </div>
  );
}

function ConversationItem({
  conversation,
  active,
  pending,
  delay,
  onSelect,
  onDelete,
}: {
  conversation: Conversation;
  active: boolean;
  pending: boolean;
  delay: number;
  onSelect: () => void;
  onDelete: () => void;
}) {
  const [removing, setRemoving] = useState(false);

  return (
    <li
      className={`group relative ${removing ? "animate-collapse" : "animate-fade-up"}`}
      style={removing ? undefined : { animationDelay: `${delay}ms` }}
      onAnimationEnd={(event) => {
        if (removing && event.target === event.currentTarget) onDelete();
      }}
    >
      <button
        type="button"
        onClick={onSelect}
        aria-current={active ? "page" : undefined}
        className={`flex min-h-10 w-full items-center gap-2 rounded-full py-2 pl-4 pr-10 text-left text-sm transition-colors duration-200 ${
          active ? "bg-surface font-semibold text-ink ring-1 ring-line" : "text-ink-2 hover:bg-surface-2 hover:text-ink"
        }`}
      >
        <span
          aria-hidden="true"
          className={`h-1.5 w-1.5 shrink-0 rounded-full bg-accent transition-all duration-300 ${active ? "opacity-100" : "scale-0 opacity-0"}`}
        />
        <span className="min-w-0 flex-1 truncate">{conversation.title}</span>
        {pending ? (
          <span className="h-2 w-2 shrink-0 animate-shimmer rounded-full border-2 border-accent" aria-label="Waiting for answer" />
        ) : null}
      </button>
      <button
        type="button"
        onClick={() => setRemoving(true)}
        aria-label={`Delete chat: ${conversation.title}`}
        className="absolute right-1 top-1/2 flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-full text-muted opacity-0 transition-all duration-150 hover:bg-danger-soft hover:text-danger focus-visible:opacity-100 group-hover:opacity-100"
      >
        <TrashIcon size={14} />
      </button>
    </li>
  );
}

export function PanelIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 18 18" fill="none" aria-hidden="true" className="block">
      <rect x="2.5" y="3" width="13" height="12" rx="2.5" stroke="currentColor" strokeWidth="1.4" />
      <path d="M7 3v12" stroke="currentColor" strokeWidth="1.4" />
    </svg>
  );
}

function PlusIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true" className="block">
      <path d="M8 3.5v9M3.5 8h9" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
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

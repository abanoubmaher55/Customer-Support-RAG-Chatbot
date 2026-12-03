"use client";

import { useState } from "react";
import { groupConversations, type Conversation } from "../lib/chatHistory";
import { LogoMark, Wordmark } from "./Logo";

type ChatSidebarProps = {
  conversations: Conversation[];
  activeId: string | null;
  pendingId: string | null;
  onSelect: (id: string) => void;
  onNewChat: () => void;
  onDelete: (id: string) => void;
  onClose?: () => void;
};

export function ChatSidebar({
  conversations,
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
    <div className="flex h-full w-72 flex-col border-r border-line bg-[#f4f2ec]">
      <div className="flex h-14 shrink-0 items-center justify-between px-4">
        <div className="flex items-center gap-2">
          <LogoMark size={26} />
          <Wordmark />
        </div>
        {onClose ? (
          <button
            type="button"
            onClick={onClose}
            aria-label="Hide chat history"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-ink-2 transition-colors hover:bg-white hover:text-ink"
          >
            <PanelIcon />
          </button>
        ) : null}
      </div>

      <div className="space-y-2 px-3">
        <button
          type="button"
          onClick={onNewChat}
          className="group flex w-full items-center gap-2 rounded-xl border border-line bg-white px-3 py-2 text-sm font-medium text-ink shadow-[0_1px_2px_rgba(28,25,21,0.04)] transition-all duration-200 hover:-translate-y-0.5 hover:shadow-[0_6px_16px_rgba(28,25,21,0.08)] active:translate-y-0"
        >
          <span className="text-brand transition-transform duration-300 group-hover:rotate-90">
            <PlusIcon />
          </span>
          New chat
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
              className="w-full rounded-xl border border-transparent bg-white/60 py-1.5 pl-8 pr-3 text-sm outline-none transition-colors placeholder:text-muted focus:border-line focus:bg-white"
            />
          </label>
        ) : null}
      </div>

      <nav aria-label="Previous chats" className="mt-3 min-h-0 flex-1 overflow-y-auto px-3 pb-4">
        {conversations.length === 0 ? (
          <p className="animate-fade-in px-2 py-6 text-center text-sm leading-6 text-muted">
            Your previous chats will appear here.
          </p>
        ) : groups.length === 0 ? (
          <p className="animate-fade-in px-2 py-6 text-center text-sm text-muted">No chats match “{query}”.</p>
        ) : (
          groups.map((group) => (
            <div key={group.label} className="mb-4">
              <h3 className="px-2 pb-1 text-xs font-medium text-muted">{group.label}</h3>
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
        className={`flex w-full items-center gap-2 rounded-xl py-2 pl-3 pr-9 text-left text-sm transition-colors duration-200 ${
          active ? "bg-white text-ink shadow-[0_1px_2px_rgba(28,25,21,0.06)]" : "text-ink-2 hover:bg-white/70 hover:text-ink"
        }`}
      >
        <span
          aria-hidden="true"
          className={`absolute left-0 top-1/2 h-4 w-[3px] -translate-y-1/2 rounded-full bg-brand transition-all duration-300 ${
            active ? "opacity-100" : "scale-y-0 opacity-0"
          }`}
        />
        <span className="min-w-0 flex-1 truncate">{conversation.title}</span>
        {pending ? (
          <span className="h-1.5 w-1.5 shrink-0 animate-pulse rounded-full bg-brand" aria-label="Waiting for answer" />
        ) : null}
      </button>
      <button
        type="button"
        onClick={() => setRemoving(true)}
        aria-label={`Delete chat: ${conversation.title}`}
        className="absolute right-1.5 top-1/2 flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded-lg text-muted opacity-0 transition-all duration-150 hover:bg-canvas hover:text-[#b3401f] focus-visible:opacity-100 group-hover:opacity-100"
      >
        <TrashIcon />
      </button>
    </li>
  );
}

export function PanelIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 18 18" fill="none" aria-hidden="true">
      <rect x="2.5" y="3" width="13" height="12" rx="2.5" stroke="currentColor" strokeWidth="1.4" />
      <path d="M7 3v12" stroke="currentColor" strokeWidth="1.4" />
    </svg>
  );
}

function PlusIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true" className="block">
      <path d="M8 3.5v9M3.5 8h9" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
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
      className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted"
    >
      <circle cx="7" cy="7" r="4.5" stroke="currentColor" strokeWidth="1.5" />
      <path d="M10.5 10.5L13.5 13.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

function TrashIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path
        d="M3 4.5h10M6.5 4.5V3h3v1.5M4.5 4.5l.6 8.1a1 1 0 001 .9h3.8a1 1 0 001-.9l.6-8.1"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

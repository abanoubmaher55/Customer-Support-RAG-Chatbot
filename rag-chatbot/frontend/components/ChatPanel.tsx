"use client";

import { FormEvent, KeyboardEvent, useEffect, useRef, useState } from "react";
import { ApiError, sendChat } from "../lib/api";
import {
  loadConversations,
  saveConversations,
  titleFrom,
  type Conversation,
} from "../lib/chatHistory";
import { usePresence } from "../lib/usePresence";
import { ChatSidebar, PanelIcon } from "./ChatSidebar";
import { IndexModal } from "./IndexModal";
import { LogoMark, Wordmark } from "./Logo";
import { MessageBubble, TypingIndicator, type ChatMessage } from "./MessageBubble";

const SUGGESTIONS = [
  "How do I reset my password?",
  "What is your refund policy?",
  "How can I track my order?",
  "How do I talk to a human agent?",
];

const GREETING = "How can I help you today?";

function newId() {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
}

export function ChatPanel() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [pendingId, setPendingId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [indexOpen, setIndexOpen] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const drawer = usePresence(drawerOpen, 200);
  const endRef = useRef<HTMLDivElement>(null);
  const composerRef = useRef<HTMLTextAreaElement>(null);
  const abortRef = useRef<{ id: string; controller: AbortController } | null>(null);

  // localStorage only exists in the browser, so history loads after mount.
  useEffect(() => {
    setConversations(loadConversations());
    setLoaded(true);
  }, []);

  useEffect(() => {
    if (loaded) saveConversations(conversations);
  }, [conversations, loaded]);

  useEffect(() => () => abortRef.current?.controller.abort(), []);

  const active = conversations.find((conversation) => conversation.id === activeId) ?? null;
  const messages = active?.messages ?? [];
  const waitingHere = pendingId !== null && pendingId === activeId;

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length, activeId, waitingHere]);

  function appendMessage(conversationId: string, message: ChatMessage) {
    setConversations((current) =>
      current.map((conversation) =>
        conversation.id === conversationId
          ? { ...conversation, messages: [...conversation.messages, message], updatedAt: Date.now() }
          : conversation,
      ),
    );
  }

  async function ask(conversationId: string, question: string) {
    const controller = new AbortController();
    abortRef.current = { id: conversationId, controller };
    setPendingId(conversationId);

    try {
      // The conversation id is the session id, so follow-ups share context.
      const response = await sendChat(
        { message: question, session_id: conversationId },
        controller.signal,
      );
      appendMessage(conversationId, {
        id: newId(),
        role: "assistant",
        content: response.answer,
        sources: response.sources,
      });
    } catch (error) {
      if (controller.signal.aborted) return;
      appendMessage(conversationId, {
        id: newId(),
        role: "assistant",
        content: error instanceof ApiError ? error.message : "Something went wrong while getting an answer.",
        isError: true,
      });
    } finally {
      if (abortRef.current?.controller === controller) {
        abortRef.current = null;
        setPendingId(null);
      }
    }
  }

  function submit(text: string) {
    const question = text.trim();
    if (!question || pendingId) return;

    const userMessage: ChatMessage = { id: newId(), role: "user", content: question };
    let conversationId = activeId;

    if (conversationId && active) {
      appendMessage(conversationId, userMessage);
    } else {
      conversationId = newId();
      const now = Date.now();
      const conversation: Conversation = {
        id: conversationId,
        title: titleFrom(question),
        createdAt: now,
        updatedAt: now,
        messages: [userMessage],
      };
      setConversations((current) => [conversation, ...current]);
      setActiveId(conversationId);
    }

    setDraft("");
    void ask(conversationId, question);
  }

  function retry(errorId: string) {
    if (!active || pendingId) return;
    const errorIndex = active.messages.findIndex((message) => message.id === errorId);
    const question = active.messages
      .slice(0, errorIndex)
      .reverse()
      .find((message) => message.role === "user")?.content;
    if (!question) return;

    const conversationId = active.id;
    setConversations((current) =>
      current.map((conversation) =>
        conversation.id === conversationId
          ? { ...conversation, messages: conversation.messages.filter((message) => message.id !== errorId) }
          : conversation,
      ),
    );
    void ask(conversationId, question);
  }

  function startNewChat() {
    setActiveId(null);
    setDraft("");
    setDrawerOpen(false);
    window.requestAnimationFrame(() => composerRef.current?.focus());
  }

  function selectConversation(id: string) {
    setActiveId(id);
    setDrawerOpen(false);
  }

  function deleteConversation(id: string) {
    if (abortRef.current?.id === id) {
      abortRef.current.controller.abort();
      abortRef.current = null;
      setPendingId(null);
    }
    setConversations((current) => current.filter((conversation) => conversation.id !== id));
    if (activeId === id) setActiveId(null);
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    submit(draft);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit(draft);
    }
  }

  const sorted = [...conversations].sort((a, b) => b.updatedAt - a.updatedAt);
  const sidebarProps = {
    conversations: sorted,
    activeId,
    pendingId,
    onSelect: selectConversation,
    onNewChat: startNewChat,
    onDelete: deleteConversation,
  };
  const isEmpty = messages.length === 0;
  const lastMessageId = messages.at(-1)?.id;

  return (
    <div className="flex h-dvh bg-canvas text-ink">
      {/* Desktop: collapsible column. */}
      <div
        className={`hidden shrink-0 overflow-hidden transition-[width] duration-300 ease-out-soft md:block ${
          sidebarOpen ? "w-72" : "w-0"
        }`}
        aria-hidden={!sidebarOpen}
        inert={!sidebarOpen}
      >
        <ChatSidebar {...sidebarProps} onClose={() => setSidebarOpen(false)} />
      </div>

      {/* Mobile: slide-in drawer. */}
      {drawer.mounted ? (
        <div className="fixed inset-0 z-40 md:hidden">
          <button
            type="button"
            aria-label="Close chat history"
            onClick={() => setDrawerOpen(false)}
            className={`absolute inset-0 bg-[#1c1915]/30 ${drawer.closing ? "animate-fade-out" : "animate-fade-in"}`}
          />
          <div className={`relative h-full w-72 shadow-xl ${drawer.closing ? "animate-slide-out-left" : "animate-slide-in-left"}`}>
            <ChatSidebar {...sidebarProps} onClose={() => setDrawerOpen(false)} />
          </div>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 animate-fade-in items-center gap-2 px-3 md:px-5">
          <button
            type="button"
            onClick={() => setDrawerOpen(true)}
            aria-label="Show chat history"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-ink-2 transition-colors hover:bg-white hover:text-ink md:hidden"
          >
            <PanelIcon />
          </button>
          {!sidebarOpen ? (
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              aria-label="Show chat history"
              className="hidden h-8 w-8 animate-fade-in items-center justify-center rounded-lg text-ink-2 transition-colors hover:bg-white hover:text-ink md:flex"
            >
              <PanelIcon />
            </button>
          ) : null}
          <div className={`flex items-center gap-2 ${sidebarOpen ? "md:hidden" : ""}`}>
            <LogoMark size={24} />
            <Wordmark />
          </div>
          {active ? (
            <p key={active.id} className="min-w-0 flex-1 animate-fade-in truncate text-center text-sm text-ink-2 md:text-left">
              <span className="hidden md:inline">{active.title}</span>
            </p>
          ) : (
            <div className="flex-1" />
          )}
          {!isEmpty ? (
            <button
              type="button"
              onClick={startNewChat}
              className="animate-fade-in rounded-full px-3 py-1.5 text-sm text-ink-2 transition-colors hover:bg-white hover:text-ink"
            >
              New chat
            </button>
          ) : null}
        </header>

        <main className="min-h-0 flex-1 overflow-y-auto">
          {isEmpty ? (
            <div key="empty" className="flex h-full flex-col items-center justify-center px-6">
              <span aria-hidden="true" className="mb-5 animate-fade-up [animation-delay:60ms]">
                <span className="block animate-float">
                  <LogoMark size={44} />
                </span>
              </span>
              <h1 className="text-center font-serif text-[2rem] font-normal tracking-tight text-ink sm:text-4xl">
                {GREETING.split(" ").map((word, index, words) => (
                  <span
                    key={`${word}-${index}`}
                    className="inline-block animate-fade-up"
                    style={{ animationDelay: `${140 + index * 70}ms` }}
                  >
                    {word}
                    {index < words.length - 1 ? " " : ""}
                  </span>
                ))}
              </h1>
              <div className="mt-8 flex max-w-2xl flex-wrap justify-center gap-2">
                {SUGGESTIONS.map((suggestion, index) => (
                  <button
                    key={suggestion}
                    type="button"
                    onClick={() => submit(suggestion)}
                    disabled={pendingId !== null}
                    className="animate-fade-up rounded-full border border-line bg-white px-4 py-2 text-sm text-ink-2 shadow-[0_1px_2px_rgba(28,25,21,0.04)] transition-all duration-200 hover:-translate-y-0.5 hover:border-[#d8d4c8] hover:text-ink hover:shadow-[0_6px_16px_rgba(28,25,21,0.08)] active:translate-y-0 disabled:opacity-60"
                    style={{ animationDelay: `${520 + index * 80}ms` }}
                  >
                    {suggestion}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div
              key={activeId ?? "none"}
              className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-4 py-8"
              aria-live="polite"
            >
              {messages.map((message) => (
                <MessageBubble
                  key={message.id}
                  message={message}
                  onRetry={message.isError && message.id === lastMessageId ? () => retry(message.id) : undefined}
                />
              ))}
              {waitingHere ? <TypingIndicator /> : null}
              <div ref={endRef} />
            </div>
          )}
        </main>

        <div className="shrink-0 px-4 pb-6 pt-2">
          <form onSubmit={handleSubmit} className="mx-auto w-full max-w-3xl animate-fade-up [animation-delay:200ms]">
            <div className="rounded-[28px] border border-line bg-white shadow-[0_1px_2px_rgba(28,25,21,0.04)] transition-[border-color,box-shadow] duration-300 focus-within:border-[#d8d4c8] focus-within:shadow-[0_8px_30px_rgba(28,25,21,0.08)]">
              <label htmlFor="composer" className="sr-only">
                Message
              </label>
              <textarea
                id="composer"
                ref={composerRef}
                rows={2}
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={handleKeyDown}
                placeholder={GREETING}
                className="max-h-48 w-full resize-none bg-transparent px-5 pt-4 pb-2 text-[16px] leading-6 text-ink outline-none placeholder:text-muted"
              />
              <div className="flex items-center justify-end px-3 pb-3">
                <button
                  type="submit"
                  aria-label="Send message"
                  disabled={draft.trim().length === 0 || pendingId !== null}
                  className="flex h-8 w-8 items-center justify-center rounded-full bg-ink text-white transition-all duration-200 hover:scale-105 active:scale-90 disabled:scale-100 disabled:bg-line disabled:text-muted"
                >
                  <ArrowUpIcon />
                </button>
              </div>
            </div>

            <div className="mt-3 flex justify-center">
              <button
                type="button"
                onClick={() => setIndexOpen(true)}
                className="group inline-flex items-center gap-2 rounded-full border border-line bg-white px-4 py-2.5 text-sm font-medium text-ink shadow-[0_1px_2px_rgba(28,25,21,0.04)] transition-all duration-200 hover:-translate-y-0.5 hover:bg-[#fffdf8] hover:shadow-[0_6px_16px_rgba(28,25,21,0.08)] active:translate-y-0"
              >
                <span className="transition-transform duration-300 group-hover:rotate-90">
                  <PlusIcon />
                </span>
                Index documents
              </button>
            </div>
          </form>
        </div>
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

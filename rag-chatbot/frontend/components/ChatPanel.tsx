"use client";

import { FormEvent, KeyboardEvent, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { ApiError, sendChat } from "../lib/api";
import { COMPANY_ID } from "../lib/config";
import {
  loadConversations,
  saveConversations,
  titleFrom,
  type ChatMessage,
  type Conversation,
} from "../lib/chatHistory";
import { usePresence } from "../lib/usePresence";
import { ChatSidebar, PanelIcon } from "./ChatSidebar";
import { ListExchange, MapExchange, type ExchangeData } from "./chat/Exchange";
import { KnowledgeDialog } from "./KnowledgeDialog";
import { LogoMark, Lockup } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";

const SUGGESTIONS = ["Where's my order?", "Return policy", "Talk to a person"];
const GREETING = "How can I help you today?";
const LAYOUT_KEY = "gx-layout";

type Layout = "map" | "list";

function newId() {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
}

/** Pairs each question with the answer that follows it. */
function toExchanges(messages: ChatMessage[], waiting: boolean): ExchangeData[] {
  const exchanges: ExchangeData[] = [];
  for (const message of messages) {
    if (message.role === "user") {
      exchanges.push({ question: message, answer: null, pending: false });
    } else if (exchanges.length > 0 && exchanges[exchanges.length - 1].answer === null) {
      exchanges[exchanges.length - 1].answer = message;
    }
  }
  const last = exchanges.at(-1);
  if (last && last.answer === null && waiting) last.pending = true;
  return exchanges;
}

export function ChatPanel() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [pendingId, setPendingId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [layout, setLayout] = useState<Layout>("map");
  const [knowledgeOpen, setKnowledgeOpen] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const drawer = usePresence(drawerOpen, 200);
  const endRef = useRef<HTMLDivElement>(null);
  const composerRef = useRef<HTMLTextAreaElement>(null);
  const abortRef = useRef<{ id: string; controller: AbortController } | null>(null);

  // localStorage only exists in the browser, so history loads after mount.
  useEffect(() => {
    setConversations(loadConversations());
    try {
      if (localStorage.getItem(LAYOUT_KEY) === "list") setLayout("list");
    } catch {
      // Storage blocked: keep the default layout.
    }
    setLoaded(true);
  }, []);

  useEffect(() => {
    if (loaded) saveConversations(conversations);
  }, [conversations, loaded]);

  useEffect(() => () => abortRef.current?.controller.abort(), []);

  const active = conversations.find((conversation) => conversation.id === activeId) ?? null;
  const messages = active?.messages ?? [];
  const waitingHere = pendingId !== null && pendingId === activeId;
  const exchanges = toExchanges(messages, waitingHere);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length, activeId, waitingHere, layout]);

  // Grow the composer with its content, up to its max height.
  useLayoutEffect(() => {
    const element = composerRef.current;
    if (!element) return;
    element.style.height = "auto";
    element.style.height = `${element.scrollHeight}px`;
  }, [draft]);

  function chooseLayout(next: Layout) {
    setLayout(next);
    try {
      localStorage.setItem(LAYOUT_KEY, next);
    } catch {
      // Storage blocked: the choice lasts for this page only.
    }
  }

  function updateConversation(conversationId: string, change: (conversation: Conversation) => Conversation) {
    setConversations((current) =>
      current.map((conversation) => (conversation.id === conversationId ? change(conversation) : conversation)),
    );
  }

  function appendMessage(conversationId: string, message: ChatMessage) {
    updateConversation(conversationId, (conversation) => ({
      ...conversation,
      messages: [...conversation.messages, message],
      updatedAt: Date.now(),
    }));
  }

  async function ask(conversationId: string, question: string) {
    const controller = new AbortController();
    abortRef.current = { id: conversationId, controller };
    setPendingId(conversationId);

    try {
      // The conversation id is the session id, so follow-ups share context.
      const response = await sendChat({ message: question, session_id: conversationId, company_id: COMPANY_ID }, controller.signal);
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

    updateConversation(active.id, (conversation) => ({
      ...conversation,
      messages: conversation.messages.filter((message) => message.id !== errorId),
    }));
    void ask(active.id, question);
  }

  function setFeedback(messageId: string, value: "up" | "down") {
    if (!active) return;
    updateConversation(active.id, (conversation) => ({
      ...conversation,
      messages: conversation.messages.map((message) =>
        message.id === messageId ? { ...message, feedback: message.feedback === value ? undefined : value } : message,
      ),
    }));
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
  const isEmpty = exchanges.length === 0;
  const earlier = exchanges.slice(0, -1);
  const latest = exchanges.at(-1);
  const canSend = draft.trim().length > 0 && pendingId === null;

  function exchangeHandlers(exchange: ExchangeData, isLast: boolean) {
    const answer = exchange.answer;
    return {
      onRetry: answer?.isError && isLast ? () => retry(answer.id) : undefined,
      onFeedback: answer && !answer.isError ? (value: "up" | "down") => setFeedback(answer.id, value) : undefined,
    };
  }

  return (
    <div className="flex h-dvh flex-col bg-bg text-ink">
      <header className="flex shrink-0 animate-fade-in flex-wrap items-center justify-between gap-3 px-4 py-3 md:px-7 md:py-4">
        <div className="flex min-w-0 items-center gap-2">
          <button
            type="button"
            onClick={() => setDrawerOpen(true)}
            aria-label="Show chat history"
            className="flex h-10 w-10 items-center justify-center rounded-full text-ink-2 transition-colors hover:bg-surface-2 hover:text-ink md:hidden"
          >
            <PanelIcon />
          </button>
          {!sidebarOpen ? (
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              aria-label="Show chat history"
              className="hidden h-10 w-10 animate-fade-in items-center justify-center rounded-full text-ink-2 transition-colors hover:bg-surface-2 hover:text-ink md:flex"
            >
              <PanelIcon />
            </button>
          ) : null}
          <button type="button" onClick={startNewChat} aria-label="Gradient X, start a new question" className="rounded-xl">
            <Lockup section="Support" />
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {!isEmpty ? (
            <div role="group" aria-label="Answer layout" className="hidden gap-2 min-[900px]:flex">
              {(["map", "list"] as const).map((option) => (
                <Pill key={option} active={layout === option} onClick={() => chooseLayout(option)} pressed={layout === option}>
                  {option === "map" ? "Map view" : "List view"}
                </Pill>
              ))}
            </div>
          ) : null}
          <Pill onClick={() => setKnowledgeOpen(true)}>
            <span className="text-accent">
              <DocsIcon />
            </span>
            <span className="hidden sm:inline">Documents</span>
            <span className="sr-only sm:hidden">Documents</span>
          </Pill>
          {!isEmpty ? <Pill onClick={startNewChat}>New question</Pill> : null}
          <ThemeToggle />
        </div>
      </header>

      <div className="flex min-h-0 flex-1">
        {/* Desktop: collapsible history column. */}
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
              className={`absolute inset-0 bg-scrim ${drawer.closing ? "animate-fade-out" : "animate-fade-in"}`}
            />
            <div
              className={`relative h-full w-72 border-r border-line ${drawer.closing ? "animate-slide-out-left" : "animate-slide-in-left"}`}
            >
              <ChatSidebar {...sidebarProps} onClose={() => setDrawerOpen(false)} />
            </div>
          </div>
        ) : null}

        <div className="flex min-w-0 flex-1 flex-col">
          <main className="min-h-0 flex-1 overflow-y-auto">
            {isEmpty ? (
              <div key="empty" className="flex min-h-full flex-col items-center justify-center px-6 py-10">
                <span aria-hidden="true" className="mb-6 animate-fade-up [animation-delay:60ms]">
                  <LogoMark size={56} />
                </span>
                <h1 className="max-w-2xl text-center font-display text-[32px] font-bold leading-tight tracking-tight text-ink sm:text-[40px]">
                  {GREETING.split(" ").map((word, index, words) => (
                    <span
                      key={`${word}-${index}`}
                      className="inline-block animate-fade-up"
                      style={{ animationDelay: `${140 + index * 70}ms` }}
                    >
                      {word}
                      {index < words.length - 1 ? " " : ""}
                    </span>
                  ))}
                </h1>
                <p className="mt-3 animate-fade-up text-center text-[15px] text-muted [animation-delay:520ms]">
                  Every question, descended to its best answer.
                </p>
                <div className="mt-8 flex max-w-2xl flex-wrap justify-center gap-2">
                  {SUGGESTIONS.map((suggestion, index) => (
                    <button
                      key={suggestion}
                      type="button"
                      onClick={() => submit(suggestion)}
                      disabled={pendingId !== null}
                      className="min-h-11 animate-fade-up rounded-full border border-dashed border-line-strong bg-surface px-[18px] text-sm text-ink transition-colors duration-200 hover:border-solid hover:border-accent disabled:opacity-60"
                      style={{ animationDelay: `${620 + index * 80}ms` }}
                    >
                      {suggestion}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <div key={activeId ?? "none"} className="mx-auto w-full max-w-[1200px] px-4 pb-6 pt-2 md:px-7" aria-live="polite">
                <div className="mx-auto flex max-w-[760px] flex-col gap-10">
                  {earlier.map((exchange) => (
                    <ListExchange key={exchange.question.id} exchange={exchange} {...exchangeHandlers(exchange, false)} />
                  ))}
                </div>
                {latest ? (
                  <div className={earlier.length > 0 ? "mt-10" : ""}>
                    {layout === "map" ? (
                      <MapExchange key={latest.question.id} exchange={latest} {...exchangeHandlers(latest, true)} />
                    ) : (
                      <div className="mx-auto max-w-[760px]">
                        <ListExchange key={latest.question.id} exchange={latest} {...exchangeHandlers(latest, true)} />
                      </div>
                    )}
                  </div>
                ) : null}
                <div ref={endRef} />
              </div>
            )}
          </main>

          <div className="shrink-0 px-4 pb-5 pt-2 md:px-7 md:pb-6">
            <form onSubmit={handleSubmit} className="mx-auto w-full max-w-[740px] animate-fade-up [animation-delay:200ms]">
              <div className="flex items-end gap-2.5 rounded-[28px] border-[1.5px] border-line bg-surface py-1.5 pl-[22px] pr-1.5 transition-colors duration-200 focus-within:border-accent">
                <label htmlFor="composer" className="sr-only">
                  Ask a question
                </label>
                <textarea
                  id="composer"
                  ref={composerRef}
                  rows={1}
                  value={draft}
                  onChange={(event) => setDraft(event.target.value)}
                  onKeyDown={handleKeyDown}
                  placeholder="Ask about orders, returns, billing…"
                  className="max-h-40 min-h-12 flex-1 resize-none bg-transparent py-3 text-[15px] leading-6 text-ink outline-none placeholder:text-muted"
                />
                <button
                  type="submit"
                  aria-label="Send question"
                  disabled={!canSend}
                  className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-accent text-on-accent transition-all duration-200 hover:scale-105 active:scale-90 disabled:scale-100 disabled:bg-surface-2 disabled:text-muted"
                >
                  <ArrowUpIcon />
                </button>
              </div>
              <p className="mt-2.5 text-center text-xs text-muted">
                Gradient X only answers from your company&apos;s documents, and always shows which ones.
              </p>
            </form>
          </div>
        </div>
      </div>

      <KnowledgeDialog open={knowledgeOpen} onClose={() => setKnowledgeOpen(false)} />
    </div>
  );
}

function Pill({
  children,
  onClick,
  active = false,
  pressed,
}: {
  children: ReactNode;
  onClick: () => void;
  active?: boolean;
  pressed?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={pressed}
      className={`inline-flex h-10 items-center gap-2 rounded-full border px-4 text-[13px] transition-colors duration-200 ${
        active
          ? "border-ink bg-ink font-semibold text-bg"
          : "border-line text-ink-2 hover:border-line-strong hover:text-ink"
      }`}
    >
      {children}
    </button>
  );
}

function ArrowUpIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 19V5M5 12l7-7 7 7" />
    </svg>
  );
}

function DocsIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true" className="block">
      <path d="M4 1.75h5.25L12.5 5v8.25a1 1 0 01-1 1h-7.5a1 1 0 01-1-1V2.75a1 1 0 011-1z" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />
      <path d="M9 1.75V5.25h3.5M5.5 8.5h5M5.5 11h3.5" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

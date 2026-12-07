"use client";

import { Fragment, FormEvent, KeyboardEvent, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import {
  ApiError,
  deleteConversation as deleteConversationRequest,
  getConversation,
  listConversations,
  sendChat,
  setMessageFeedback,
} from "../lib/api";
import { fromMessage, fromSummary, titleFrom, type ChatMessage, type Conversation } from "../lib/chatHistory";
import type { CompanyPublic } from "../lib/types";
import { usePresence } from "../lib/usePresence";
import { ChatSidebar, PanelIcon, type HistoryStatus } from "./ChatSidebar";
import { ListExchange, MapExchange, type ExchangeData } from "./chat/Exchange";
import { LogoMark } from "./Logo";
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

function errorText(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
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

/**
 * The customer chat for one company. The visitor session must exist before
 * this mounts; every request below authenticates with it.
 */
export function ChatPanel({ company }: { company: CompanyPublic }) {
  const slug = company.slug;
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [historyStatus, setHistoryStatus] = useState<HistoryStatus>("loading");
  const [historyAttempt, setHistoryAttempt] = useState(0);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [pendingId, setPendingId] = useState<string | null>(null);
  const [openingId, setOpeningId] = useState<string | null>(null);
  const [openError, setOpenError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [layout, setLayout] = useState<Layout>("map");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const drawer = usePresence(drawerOpen, 200);
  const endRef = useRef<HTMLDivElement>(null);
  const composerRef = useRef<HTMLTextAreaElement>(null);
  const abortRef = useRef<{ id: string; controller: AbortController } | null>(null);
  const openRef = useRef<AbortController | null>(null);

  useEffect(() => {
    document.title = `${company.name} · Support`;
  }, [company.name]);

  useEffect(() => {
    try {
      if (localStorage.getItem(LAYOUT_KEY) === "list") setLayout("list");
    } catch {
      // Storage blocked: keep the default layout.
    }
  }, []);

  // Previous chats come from the server. A chat started before they arrive is kept.
  useEffect(() => {
    const controller = new AbortController();
    setHistoryStatus("loading");
    listConversations(slug, controller.signal)
      .then((response) => {
        // An answer that failed can leave an empty conversation behind on the server: skip those.
        const fromServer = response.conversations.filter((summary) => summary.message_count > 0).map(fromSummary);
        setConversations((current) => {
          const known = new Set(current.map((conversation) => conversation.id));
          return [...current, ...fromServer.filter((conversation) => !known.has(conversation.id))];
        });
        setHistoryStatus("ready");
      })
      .catch(() => {
        if (!controller.signal.aborted) setHistoryStatus("error");
      });
    return () => controller.abort();
  }, [slug, historyAttempt]);

  useEffect(
    () => () => {
      abortRef.current?.controller.abort();
      openRef.current?.abort();
    },
    [],
  );

  const active = conversations.find((conversation) => conversation.id === activeId) ?? null;
  const messages = active?.messages ?? [];
  const waitingHere = pendingId !== null && pendingId === activeId;
  const exchanges = toExchanges(messages, waitingHere);
  // A saved conversation shows its thread only once the messages have loaded.
  const threadNotReady = active !== null && active.saved && !active.loaded;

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

  /**
   * Sends one question. `localId` is the conversation in this page's state;
   * `serverId` is null when the server has no conversation for it yet.
   */
  async function ask(localId: string, serverId: string | null, question: string, questionId: string) {
    const controller = new AbortController();
    abortRef.current = { id: localId, controller };
    setPendingId(localId);

    try {
      const response = await sendChat(slug, { message: question, conversation_id: serverId }, controller.signal);
      const answer: ChatMessage = {
        id: response.assistant_message_id,
        role: "assistant",
        content: response.answer,
        sources: response.sources,
      };
      // Swap the page's temporary ids for the server's.
      updateConversation(localId, (conversation) => ({
        ...conversation,
        id: response.conversation_id,
        title: response.title,
        saved: true,
        loaded: true,
        updatedAt: Date.now(),
        messages: [
          ...conversation.messages.map((message) =>
            message.id === questionId ? { ...message, id: response.user_message_id } : message,
          ),
          answer,
        ],
      }));
      if (response.conversation_id !== localId) {
        setActiveId((current) => (current === localId ? response.conversation_id : current));
      }
    } catch (error) {
      if (controller.signal.aborted) return;
      appendMessage(localId, {
        id: newId(),
        role: "assistant",
        content: errorText(error, "Something went wrong while getting an answer."),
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
    if (!question || pendingId || threadNotReady) return;

    setNotice(null);
    const userMessage: ChatMessage = { id: newId(), role: "user", content: question };

    if (active) {
      appendMessage(active.id, userMessage);
      setDraft("");
      void ask(active.id, active.saved ? active.id : null, question, userMessage.id);
      return;
    }

    const now = Date.now();
    const conversation: Conversation = {
      id: newId(),
      title: titleFrom(question),
      createdAt: now,
      updatedAt: now,
      messages: [userMessage],
      saved: false,
      loaded: true,
    };
    setConversations((current) => [conversation, ...current]);
    setActiveId(conversation.id);
    setDraft("");
    void ask(conversation.id, null, question, userMessage.id);
  }

  function retry(errorId: string) {
    if (!active || pendingId) return;
    const errorIndex = active.messages.findIndex((message) => message.id === errorId);
    const question = active.messages
      .slice(0, errorIndex)
      .reverse()
      .find((message) => message.role === "user");
    if (!question) return;

    updateConversation(active.id, (conversation) => ({
      ...conversation,
      messages: conversation.messages.filter((message) => message.id !== errorId),
    }));
    void ask(active.id, active.saved ? active.id : null, question.content, question.id);
  }

  function applyFeedback(conversationId: string, messageId: string, value: "up" | "down" | undefined) {
    updateConversation(conversationId, (conversation) => ({
      ...conversation,
      messages: conversation.messages.map((message) => (message.id === messageId ? { ...message, feedback: value } : message)),
    }));
  }

  function setFeedback(messageId: string, value: "up" | "down") {
    if (!active) return;
    const conversationId = active.id;
    const previous = active.messages.find((message) => message.id === messageId)?.feedback;
    const next = previous === value ? undefined : value;
    applyFeedback(conversationId, messageId, next);
    setMessageFeedback(slug, messageId, next ?? null).catch((error: unknown) => {
      applyFeedback(conversationId, messageId, previous);
      setNotice(errorText(error, "Your feedback wasn't saved. Try again."));
    });
  }

  async function openConversation(conversation: Conversation) {
    openRef.current?.abort();
    const controller = new AbortController();
    openRef.current = controller;
    setOpeningId(conversation.id);
    setOpenError(null);

    try {
      const detail = await getConversation(slug, conversation.id, controller.signal);
      updateConversation(conversation.id, (current) => ({
        ...current,
        title: detail.title,
        messages: detail.messages.map(fromMessage),
        loaded: true,
      }));
    } catch (error) {
      if (controller.signal.aborted) return;
      setOpenError(errorText(error, "This chat couldn't be loaded."));
    } finally {
      if (openRef.current === controller) {
        openRef.current = null;
        setOpeningId(null);
      }
    }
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
    const conversation = conversations.find((item) => item.id === id);
    if (conversation?.saved && !conversation.loaded && openingId !== id) {
      void openConversation(conversation);
    }
  }

  function deleteConversation(id: string) {
    if (abortRef.current?.id === id) {
      abortRef.current.controller.abort();
      abortRef.current = null;
      setPendingId(null);
    }
    const removed = conversations.find((conversation) => conversation.id === id);
    setConversations((current) => current.filter((conversation) => conversation.id !== id));
    if (activeId === id) setActiveId(null);
    if (!removed?.saved) return;

    deleteConversationRequest(slug, id).catch((error: unknown) => {
      setConversations((current) => (current.some((conversation) => conversation.id === id) ? current : [...current, removed]));
      setNotice(errorText(error, "That chat couldn't be deleted. Try again."));
    });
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
    status: historyStatus,
    onRetryLoad: () => setHistoryAttempt((attempt) => attempt + 1),
    activeId,
    pendingId,
    onSelect: selectConversation,
    onNewChat: startNewChat,
    onDelete: deleteConversation,
  };
  const isEmpty = active === null;
  const earlier = exchanges.slice(0, -1);
  const latest = exchanges.at(-1);
  const canSend = draft.trim().length > 0 && pendingId === null && !threadNotReady;
  const greeting = company.welcome_message?.trim() || GREETING;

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
          <button type="button" onClick={startNewChat} aria-label={`${company.name}, start a new question`} className="min-w-0 rounded-xl">
            <CompanyLockup company={company} />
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
                  <CompanyMark company={company} size={56} />
                </span>
                <h1 className="max-w-2xl text-center font-display text-[32px] font-bold leading-tight tracking-tight text-ink sm:text-[40px]">
                  {/* The space sits between the spans: an inline-block drops its own trailing space. */}
                  {greeting.split(" ").map((word, index, words) => (
                    <Fragment key={`${word}-${index}`}>
                      <span
                        className="inline-block animate-fade-up"
                        style={{ animationDelay: `${140 + index * 70}ms` }}
                      >
                        {word}
                      </span>
                      {index < words.length - 1 ? " " : null}
                    </Fragment>
                  ))}
                </h1>
                <p className="mt-3 animate-fade-up text-center text-[15px] text-muted [animation-delay:520ms]">
                  Ask {company.name} support anything.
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
            ) : threadNotReady ? (
              <div key={`status-${activeId}`} className="flex min-h-full flex-col items-center justify-center gap-4 px-6 py-10 text-center">
                {openError && openingId === null ? (
                  <>
                    <p role="alert" className="max-w-sm text-[15px] text-ink-2">
                      {openError}
                    </p>
                    <Pill onClick={() => active && void openConversation(active)}>Try again</Pill>
                  </>
                ) : (
                  <p role="status" className="animate-shimmer text-[15px] text-muted">
                    Loading this chat…
                  </p>
                )}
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
              {notice ? (
                <p role="alert" className="mt-2.5 text-center text-xs text-danger">
                  {notice}
                </p>
              ) : (
                <p className="mt-2.5 text-center text-xs text-muted">
                  Answers come only from {company.name}&apos;s documents, and always show which ones.
                </p>
              )}
            </form>
          </div>
        </div>
      </div>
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

/** The company's logo when it has one, otherwise the Gradient X mark. */
function CompanyMark({ company, size }: { company: CompanyPublic; size: number }) {
  if (!company.logo_url) return <LogoMark size={size} />;
  return (
    // eslint-disable-next-line @next/next/no-img-element -- logos are arbitrary external URLs
    <img src={company.logo_url} alt="" width={size} height={size} className="block rounded-full object-cover" style={{ width: size, height: size }} />
  );
}

function CompanyLockup({ company }: { company: CompanyPublic }) {
  return (
    <span className="flex min-w-0 items-center gap-2.5">
      <CompanyMark company={company} size={34} />
      <span className="truncate font-display text-[18px] font-extrabold leading-none tracking-tight text-ink">{company.name}</span>
      <span className="whitespace-nowrap border-l border-line pl-2.5 text-[13px] text-muted">Support</span>
    </span>
  );
}

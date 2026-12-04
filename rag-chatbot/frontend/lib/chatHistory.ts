import type { Source } from "./types";

export type ChatRole = "user" | "assistant";

export type ChatMessage = {
  id: string;
  role: ChatRole;
  content: string;
  sources?: Source[];
  isError?: boolean;
  /** The reader's Helpful / Not quite choice on an answer, kept with the chat. */
  feedback?: "up" | "down";
};

/*
 * Previous chats live in this browser's localStorage. The backend has no
 * history endpoint; each conversation's id doubles as the session_id sent
 * with POST /chat, so a server-side history can be keyed the same way later.
 */

export type Conversation = {
  id: string;
  title: string;
  /** epoch ms */
  createdAt: number;
  /** epoch ms */
  updatedAt: number;
  messages: ChatMessage[];
};

const STORAGE_KEY = "rag-chat-history-v1";
const MAX_CONVERSATIONS = 50;

export function loadConversations(): Conversation[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter(isConversation)
      .sort((a, b) => b.updatedAt - a.updatedAt);
  } catch {
    return [];
  }
}

export function saveConversations(conversations: Conversation[]) {
  try {
    const kept = [...conversations]
      .sort((a, b) => b.updatedAt - a.updatedAt)
      .slice(0, MAX_CONVERSATIONS);
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(kept));
  } catch {
    // Storage full or blocked (private mode): history just isn't persisted.
  }
}

export function titleFrom(question: string) {
  const oneLine = question.replace(/\s+/g, " ").trim();
  return oneLine.length > 48 ? `${oneLine.slice(0, 47)}…` : oneLine;
}

export type ConversationGroup = { label: string; items: Conversation[] };

/** Buckets conversations by last activity: Today, Yesterday, Previous 7 days, Older. */
export function groupConversations(conversations: Conversation[], now = new Date()): ConversationGroup[] {
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const day = 86_400_000;
  const buckets: ConversationGroup[] = [
    { label: "Today", items: [] },
    { label: "Yesterday", items: [] },
    { label: "Previous 7 days", items: [] },
    { label: "Older", items: [] },
  ];
  for (const conversation of conversations) {
    const t = conversation.updatedAt;
    const index = t >= startOfToday ? 0 : t >= startOfToday - day ? 1 : t >= startOfToday - 7 * day ? 2 : 3;
    buckets[index].items.push(conversation);
  }
  return buckets.filter((bucket) => bucket.items.length > 0);
}

function isConversation(value: unknown): value is Conversation {
  if (!value || typeof value !== "object") return false;
  const c = value as Partial<Conversation>;
  return (
    typeof c.id === "string" &&
    typeof c.title === "string" &&
    typeof c.createdAt === "number" &&
    typeof c.updatedAt === "number" &&
    Array.isArray(c.messages)
  );
}

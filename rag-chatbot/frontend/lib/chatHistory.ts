import type { ConversationSummary, MessageResponse, Source } from "./types";

export type ChatRole = "user" | "assistant";

export type ChatMessage = {
  id: string;
  role: ChatRole;
  content: string;
  sources?: Source[];
  /** A failed request shown in the thread; never stored on the server. */
  isError?: boolean;
  /** The reader's Helpful / Not quite choice on an answer. */
  feedback?: "up" | "down";
};

/*
 * Conversations live in PostgreSQL, per visitor. The sidebar loads the
 * summaries; a conversation's messages load when it is first opened.
 */

export type Conversation = {
  id: string;
  title: string;
  /** epoch ms */
  createdAt: number;
  /** epoch ms */
  updatedAt: number;
  messages: ChatMessage[];
  /** false until the server has it: a first question still waiting for its answer, or one that failed. */
  saved: boolean;
  /** true once `messages` holds the full thread from the server. */
  loaded: boolean;
};

export function fromSummary(summary: ConversationSummary): Conversation {
  return {
    id: summary.id,
    title: summary.title,
    createdAt: Date.parse(summary.created_at),
    updatedAt: Date.parse(summary.updated_at),
    messages: [],
    saved: true,
    loaded: false,
  };
}

export function fromMessage(message: MessageResponse): ChatMessage {
  return {
    id: message.id,
    role: message.role,
    content: message.content,
    sources: message.sources,
    feedback: message.feedback ?? undefined,
  };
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

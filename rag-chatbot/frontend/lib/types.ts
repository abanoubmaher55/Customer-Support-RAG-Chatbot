export type ChatRequest = {
  message: string;
  session_id?: string | null;
};

export type Source = {
  filename: string;
  page: number | null;
  snippet: string;
};

export type ChatResponse = {
  answer: string;
  sources: Source[];
};

export type IndexResponse = {
  status: string;
  indexed_count: number;
  filenames: string[];
};

export type IndexStatusResponse = {
  total_documents: number;
  total_chunks: number;
};

export type DeleteIndexResponse = {
  status: string;
  deleted_chunks: number;
};

/*
 * Admin analytics contract: GET /admin/analytics?days=<7|30|90>
 * Not served by the backend yet; the admin view falls back to sample data.
 * A question counts as "answered" when retrieval returned at least one source.
 */

export type AnalyticsSummary = {
  total_questions: number;
  total_conversations: number;
  answered_questions: number;
  avg_response_ms: number;
};

export type DailyCount = {
  /** ISO date, YYYY-MM-DD */
  date: string;
  questions: number;
  unanswered: number;
};

export type FrequentQuestion = {
  question: string;
  count: number;
  /** 0..1 share of times this question got a sourced answer */
  answered_rate: number;
  /** ISO timestamp */
  last_asked: string;
};

export type TopicCount = {
  topic: string;
  count: number;
};

export type SourceUsage = {
  filename: string;
  citations: number;
};

export type RecentQuestion = {
  question: string;
  /** ISO timestamp */
  asked_at: string;
  answered: boolean;
  response_ms: number;
};

export type AnalyticsResponse = {
  range_days: number;
  summary: AnalyticsSummary;
  /** One entry per day in the range, oldest first. */
  daily: DailyCount[];
  /** 24 entries: questions per hour of day (server local time). */
  hourly: number[];
  top_questions: FrequentQuestion[];
  unanswered_questions: FrequentQuestion[];
  topics: TopicCount[];
  top_sources: SourceUsage[];
  recent_questions: RecentQuestion[];
};

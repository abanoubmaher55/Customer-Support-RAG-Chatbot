export type ChatRequest = {
  message: string;
  company_id: string;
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

export type IndexedDocument = {
  filename: string;
  chunks: number;
  /** Distinct PDF pages with text; null for .txt / .md files. */
  pages: number | null;
};

/** GET /index/documents */
export type IndexDocumentsResponse = {
  documents: IndexedDocument[];
};

/** DELETE /index/documents/{filename} */
export type DeleteDocumentResponse = {
  status: string;
  filename: string;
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
  /** 24 entries: questions per hour of day (viewer's local time, via tz_offset_minutes). */
  hourly: number[];
  top_questions: FrequentQuestion[];
  unanswered_questions: FrequentQuestion[];
  topics: TopicCount[];
  top_sources: SourceUsage[];
  recent_questions: RecentQuestion[];
  /** Automatic topic discovery: UMAP + HDBSCAN (K-Means fallback) over question embeddings. */
  topic_clusters?: TopicClusterReport;
};

export type TopicPoint = {
  /** 2-D UMAP projection, scaled to 0..1 */
  x: number;
  y: number;
  /** -1 when the question fits no topic (HDBSCAN noise) */
  topic_id: number;
  question: string;
};

export type TopicCluster = {
  id: number;
  label: string;
  keywords: string[];
  count: number;
  /** 0..1 share of the range's questions */
  share: number;
  /** 0..1 share of the previous equal-length period; null when there was no data */
  previous_share: number | null;
  answered_rate: number;
  /** Questions closest to the topic centre */
  examples: string[];
  centroid: TopicPoint;
};

export type TopicClusterReport = {
  status: "ok" | "not_enough_data" | "unavailable";
  method: "hdbscan" | "kmeans" | "none";
  label_source: "llm" | "keywords" | "mixed";
  message: string | null;
  /** One-sentence headline, e.g. "40% of customer questions this week are about Shipping delays." */
  insight: string | null;
  question_count: number;
  embedded_count: number;
  noise_count: number;
  params: Record<string, number | string>;
  topics: TopicCluster[];
  points: TopicPoint[];
  generated_at: string;
};

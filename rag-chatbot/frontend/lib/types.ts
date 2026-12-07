/*
 * Shapes of the backend's JSON. IDs are UUID strings and timestamps are
 * ISO-8601 strings. The backend reads the company from the token or the
 * /c/{slug} path: no request carries a company_id.
 */

/* ---------------------------------------------------------------- Auth */

export type UserRole = "customer" | "admin" | "super_admin";

export type AuthUser = {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  company_id: string | null;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
};

/** GET /c/{slug}/public */
export type CompanyPublic = {
  id: string;
  name: string;
  slug: string;
  logo_url: string | null;
  welcome_message: string | null;
  primary_color: string | null;
  /** e.g. "/c/acme" */
  chat_url_path: string;
};

/** POST /auth/login, /auth/refresh and /c/{slug}/visitor */
export type TokenResponse = {
  access_token: string;
  refresh_token: string;
  token_type: string;
  /** Access token lifetime in seconds. */
  expires_in: number;
  user: AuthUser;
  company: CompanyPublic | null;
};

export type LoginRequest = {
  email: string;
  password: string;
  /** Only needed when the server answers 409: the email is an admin in several companies. */
  company_slug?: string | null;
};

export type RefreshTokenRequest = {
  refresh_token: string;
};

export type VisitorSessionRequest = {
  display_name?: string | null;
};

/** GET /auth/me */
export type AuthMeResponse = {
  user: AuthUser;
  company: CompanyPublic | null;
};

export type LogoutResponse = {
  status: string;
};

/* ---------------------------------------------------------------- Customer chat */

export type ChatRequest = {
  message: string;
  /** null starts a new conversation. */
  conversation_id?: string | null;
};

export type Source = {
  filename: string;
  page: number | null;
  snippet: string;
};

export type ChatResponse = {
  conversation_id: string;
  title: string;
  user_message_id: string;
  assistant_message_id: string;
  answer: string;
  sources: Source[];
};

export type Feedback = "up" | "down";

export type MessageResponse = {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources: Source[];
  feedback: Feedback | null;
  response_ms: number | null;
  created_at: string;
};

export type ConversationSummary = {
  id: string;
  title: string;
  message_count: number;
  created_at: string;
  updated_at: string;
};

/** GET /c/{slug}/conversations */
export type ConversationListResponse = {
  conversations: ConversationSummary[];
};

/** GET /c/{slug}/conversations/{id} */
export type ConversationDetail = ConversationSummary & {
  messages: MessageResponse[];
};

export type FeedbackRequest = {
  feedback: Feedback | null;
};

export type DeleteConversationResponse = {
  status: string;
  conversation_id: string;
};

/* ---------------------------------------------------------------- Knowledge base (admin) */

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
  id?: string | null;
  file_size_bytes?: number | null;
  /** UUID of the admin who uploaded it. */
  uploaded_by?: string | null;
  created_at?: string | null;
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
 * Admin analytics: GET /admin/analytics?days=<7|30|90>, scoped to the admin's company.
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
  /** Opens the full thread in /admin/conversations; null for seeded demo questions. */
  conversation_id: string | null;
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

/** DELETE /admin/analytics/demo-questions */
export type DeleteDemoResponse = {
  status: string;
  deleted_questions: number;
};

/* ---------------------------------------------------------------- Company admin */

export type AdminTeamMember = {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  last_login_at: string | null;
};

/** GET /admin/company */
export type AdminCompanyInfo = CompanyPublic & {
  admins: AdminTeamMember[];
};

export type AdminConversationSummary = ConversationSummary & {
  visitor_id: string;
  visitor_name: string;
};

/** GET /admin/conversations?page=&limit=&search= */
export type AdminConversationListResponse = {
  conversations: AdminConversationSummary[];
  total: number;
  page: number;
  limit: number;
};

/** GET /admin/conversations/{id} */
export type AdminConversationDetail = AdminConversationSummary & {
  messages: MessageResponse[];
};

/* ---------------------------------------------------------------- Super admin */

export type CompanyDetail = {
  id: string;
  name: string;
  slug: string;
  chat_url_path: string;
  created_by: string | null;
  logo_url: string | null;
  welcome_message: string | null;
  primary_color: string | null;
  settings: Record<string, unknown>;
  is_active: boolean;
  admin_count: number;
  customer_count: number;
  document_count: number;
  created_at: string;
  updated_at: string;
};

/** GET /super-admin/companies */
export type CompanyListResponse = {
  companies: CompanyDetail[];
};

export type CompanyCreateRequest = {
  name: string;
  slug: string;
  logo_url?: string | null;
  welcome_message?: string | null;
  /** 6-digit hex, e.g. "#2563EB" */
  primary_color?: string | null;
  settings?: Record<string, unknown>;
};

export type CompanyUpdateRequest = {
  name?: string;
  logo_url?: string | null;
  welcome_message?: string | null;
  primary_color?: string | null;
  settings?: Record<string, unknown>;
  is_active?: boolean;
};

export type CompanyAdminCreateRequest = {
  email: string;
  /** At least 8 characters. */
  password: string;
  full_name: string;
};

export type CompanyAdminUpdateRequest = {
  full_name?: string;
  password?: string;
  is_active?: boolean;
};

/** GET /super-admin/companies/{id}/admins */
export type CompanyAdminListResponse = {
  company_id: string;
  admins: AuthUser[];
};

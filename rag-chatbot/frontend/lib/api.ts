import { adminAuth } from "./adminAuth";
import { jsonBody, request } from "./http";
import type {
  AdminCompanyInfo,
  AdminConversationDetail,
  AdminConversationListResponse,
  AnalyticsResponse,
  AuthMeResponse,
  AuthUser,
  ChatRequest,
  ChatResponse,
  CompanyAdminCreateRequest,
  CompanyAdminListResponse,
  CompanyAdminUpdateRequest,
  CompanyCreateRequest,
  CompanyDetail,
  CompanyListResponse,
  CompanyPublic,
  CompanyUpdateRequest,
  ConversationDetail,
  ConversationListResponse,
  DeleteConversationResponse,
  DeleteDemoResponse,
  DeleteDocumentResponse,
  DeleteIndexResponse,
  Feedback,
  IndexDocumentsResponse,
  IndexResponse,
  IndexStatusResponse,
  LoginRequest,
  LogoutResponse,
  MessageResponse,
  TokenResponse,
} from "./types";
import { visitorAuth } from "./visitorAuth";

export { ApiError, createVisitorSession, refreshTokens } from "./http";

/* ---------------------------------------------------------------- Admin & Super Admin auth */

export function login(body: LoginRequest): Promise<TokenResponse> {
  return request<TokenResponse>("/auth/login", jsonBody(body, { method: "POST" }));
}

export function logout(refreshToken: string): Promise<LogoutResponse> {
  return request<LogoutResponse>("/auth/logout", jsonBody({ refresh_token: refreshToken }, { method: "POST" }));
}

export function getMe(signal?: AbortSignal): Promise<AuthMeResponse> {
  return request<AuthMeResponse>("/auth/me", { signal }, adminAuth);
}

/* ---------------------------------------------------------------- Customer chat (visitor token) */

function companyPath(slug: string) {
  return `/c/${encodeURIComponent(slug)}`;
}

/** 404 when the company does not exist or is inactive. */
export function getCompanyPublic(slug: string, signal?: AbortSignal): Promise<CompanyPublic> {
  return request<CompanyPublic>(`${companyPath(slug)}/public`, { signal });
}

export function sendChat(slug: string, body: ChatRequest, signal?: AbortSignal): Promise<ChatResponse> {
  return request<ChatResponse>(`${companyPath(slug)}/chat`, jsonBody(body, { method: "POST", signal }), visitorAuth(slug));
}

export function listConversations(slug: string, signal?: AbortSignal): Promise<ConversationListResponse> {
  return request<ConversationListResponse>(`${companyPath(slug)}/conversations`, { signal }, visitorAuth(slug));
}

export function getConversation(slug: string, conversationId: string, signal?: AbortSignal): Promise<ConversationDetail> {
  return request<ConversationDetail>(
    `${companyPath(slug)}/conversations/${encodeURIComponent(conversationId)}`,
    { signal },
    visitorAuth(slug),
  );
}

export function deleteConversation(slug: string, conversationId: string): Promise<DeleteConversationResponse> {
  return request<DeleteConversationResponse>(
    `${companyPath(slug)}/conversations/${encodeURIComponent(conversationId)}`,
    { method: "DELETE" },
    visitorAuth(slug),
  );
}

export function setMessageFeedback(slug: string, messageId: string, feedback: Feedback | null): Promise<MessageResponse> {
  return request<MessageResponse>(
    `${companyPath(slug)}/messages/${encodeURIComponent(messageId)}/feedback`,
    jsonBody({ feedback }, { method: "PATCH" }),
    visitorAuth(slug),
  );
}

/* ---------------------------------------------------------------- Knowledge base (company admin) */

export function indexDocuments(files: File[]): Promise<IndexResponse> {
  const form = new FormData();
  for (const file of files) {
    form.append("files", file);
  }
  return request<IndexResponse>("/index/upload", { method: "POST", body: form }, adminAuth);
}

export function getIndexStatus(signal?: AbortSignal): Promise<IndexStatusResponse> {
  return request<IndexStatusResponse>("/index/status", { signal }, adminAuth);
}

export function listDocuments(signal?: AbortSignal): Promise<IndexDocumentsResponse> {
  return request<IndexDocumentsResponse>("/index/documents", { signal }, adminAuth);
}

export function deleteDocument(filename: string): Promise<DeleteDocumentResponse> {
  return request<DeleteDocumentResponse>(`/index/documents/${encodeURIComponent(filename)}`, { method: "DELETE" }, adminAuth);
}

export function clearIndex(): Promise<DeleteIndexResponse> {
  return request<DeleteIndexResponse>("/index", { method: "DELETE" }, adminAuth);
}

/* ---------------------------------------------------------------- Company admin */

export function getAdminCompany(signal?: AbortSignal): Promise<AdminCompanyInfo> {
  return request<AdminCompanyInfo>("/admin/company", { signal }, adminAuth);
}

export function getAnalytics(days: number, signal?: AbortSignal): Promise<AnalyticsResponse> {
  // getTimezoneOffset lets the backend bucket days and hours in the viewer's local time.
  const tz = new Date().getTimezoneOffset();
  return request<AnalyticsResponse>(`/admin/analytics?days=${days}&tz_offset_minutes=${tz}`, { signal }, adminAuth);
}

export function deleteDemoQuestions(): Promise<DeleteDemoResponse> {
  return request<DeleteDemoResponse>("/admin/analytics/demo-questions", { method: "DELETE" }, adminAuth);
}

export function listAdminConversations(
  params: { page?: number; limit?: number; search?: string } = {},
  signal?: AbortSignal,
): Promise<AdminConversationListResponse> {
  const query = new URLSearchParams();
  if (params.page) query.set("page", String(params.page));
  if (params.limit) query.set("limit", String(params.limit));
  if (params.search?.trim()) query.set("search", params.search.trim());
  const suffix = query.size ? `?${query}` : "";
  return request<AdminConversationListResponse>(`/admin/conversations${suffix}`, { signal }, adminAuth);
}

export function getAdminConversation(conversationId: string, signal?: AbortSignal): Promise<AdminConversationDetail> {
  return request<AdminConversationDetail>(`/admin/conversations/${encodeURIComponent(conversationId)}`, { signal }, adminAuth);
}

/* ---------------------------------------------------------------- Super admin */

export function listCompanies(signal?: AbortSignal): Promise<CompanyListResponse> {
  return request<CompanyListResponse>("/super-admin/companies", { signal }, adminAuth);
}

export function createCompany(body: CompanyCreateRequest): Promise<CompanyDetail> {
  return request<CompanyDetail>("/super-admin/companies", jsonBody(body, { method: "POST" }), adminAuth);
}

export function updateCompany(companyId: string, body: CompanyUpdateRequest): Promise<CompanyDetail> {
  return request<CompanyDetail>(
    `/super-admin/companies/${encodeURIComponent(companyId)}`,
    jsonBody(body, { method: "PATCH" }),
    adminAuth,
  );
}

export function listCompanyAdmins(companyId: string, signal?: AbortSignal): Promise<CompanyAdminListResponse> {
  return request<CompanyAdminListResponse>(`/super-admin/companies/${encodeURIComponent(companyId)}/admins`, { signal }, adminAuth);
}

export function createCompanyAdmin(companyId: string, body: CompanyAdminCreateRequest): Promise<AuthUser> {
  return request<AuthUser>(
    `/super-admin/companies/${encodeURIComponent(companyId)}/admins`,
    jsonBody(body, { method: "POST" }),
    adminAuth,
  );
}

export function updateCompanyAdmin(userId: string, body: CompanyAdminUpdateRequest): Promise<AuthUser> {
  return request<AuthUser>(`/super-admin/admins/${encodeURIComponent(userId)}`, jsonBody(body, { method: "PATCH" }), adminAuth);
}

import { API_URL, COMPANY_ID } from "./config";
import type {
  AnalyticsResponse,
  ChatRequest,
  ChatResponse,
  DeleteDocumentResponse,
  DeleteIndexResponse,
  IndexDocumentsResponse,
  IndexResponse,
  IndexStatusResponse,
} from "./types";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number | null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, init);
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new ApiError("Can't reach the server. Check that the backend is running.", null);
  }

  if (!response.ok) {
    throw new ApiError(await readErrorDetail(response), response.status);
  }
  return (await response.json()) as T;
}

async function readErrorDetail(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") {
      return body.detail;
    }
  } catch {
    // Non-JSON error body: fall through to the status text.
  }
  return `Request failed (${response.status}${response.statusText ? ` ${response.statusText}` : ""}).`;
}

export function sendChat(body: ChatRequest, signal?: AbortSignal): Promise<ChatResponse> {
  return request<ChatResponse>("/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
}

export function indexDocuments(files: File[]): Promise<IndexResponse> {
  const form = new FormData();
  form.append("company_id", COMPANY_ID);
  for (const file of files) {
    form.append("files", file);
  }
  return request<IndexResponse>("/index/upload", { method: "POST", body: form });
}

export function getIndexStatus(signal?: AbortSignal): Promise<IndexStatusResponse> {
  return request<IndexStatusResponse>(`/index/status?company_id=${encodeURIComponent(COMPANY_ID)}`, { signal });
}

export function listDocuments(signal?: AbortSignal): Promise<IndexDocumentsResponse> {
  return request<IndexDocumentsResponse>(`/index/documents?company_id=${encodeURIComponent(COMPANY_ID)}`, { signal });
}

export function deleteDocument(filename: string): Promise<DeleteDocumentResponse> {
  return request<DeleteDocumentResponse>(`/index/documents/${encodeURIComponent(filename)}?company_id=${encodeURIComponent(COMPANY_ID)}`, {
    method: "DELETE",
  });
}

export function clearIndex(): Promise<DeleteIndexResponse> {
  return request<DeleteIndexResponse>(`/index?company_id=${encodeURIComponent(COMPANY_ID)}`, { method: "DELETE" });
}

export function getAnalytics(days: number, signal?: AbortSignal): Promise<AnalyticsResponse> {
  // getTimezoneOffset lets the backend bucket days and hours in the viewer's local time.
  const tz = new Date().getTimezoneOffset();
  return request<AnalyticsResponse>(`/admin/analytics?days=${days}&tz_offset_minutes=${tz}`, { signal });
}

import { API_URL } from "./config";
import type { RefreshTokenRequest, TokenResponse, VisitorSessionRequest } from "./types";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number | null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/**
 * How a request authenticates. `recover` runs once after a 401 and resolves
 * true when a fresh access token is ready to retry with.
 */
export type RequestAuth = {
  accessToken(): string | null;
  recover(rejectedToken: string | null): Promise<boolean>;
};

export async function request<T>(path: string, init: RequestInit = {}, auth?: RequestAuth): Promise<T> {
  const sentToken = auth?.accessToken() ?? null;
  let response = await send(path, init, sentToken);

  if (response.status === 401 && auth && (await auth.recover(sentToken))) {
    response = await send(path, init, auth.accessToken());
  }

  if (!response.ok) {
    throw new ApiError(await readErrorDetail(response), response.status);
  }
  return (await response.json()) as T;
}

async function send(path: string, init: RequestInit, token: string | null): Promise<Response> {
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  try {
    return await fetch(`${API_URL}${path}`, { ...init, headers });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new ApiError("Can't reach the server. Check that the backend is running.", null);
  }
}

async function readErrorDetail(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") {
      return body.detail;
    }
    // FastAPI validation errors: [{ msg: "Value error, …", loc: [...] }, …]
    if (Array.isArray(body.detail)) {
      const first = body.detail[0] as { msg?: unknown } | undefined;
      if (typeof first?.msg === "string") return first.msg.replace(/^Value error, /, "");
    }
  } catch {
    // Non-JSON error body: fall through to the status text.
  }
  return `Request failed (${response.status}${response.statusText ? ` ${response.statusText}` : ""}).`;
}

export function jsonBody(body: unknown, init: RequestInit = {}): RequestInit {
  return {
    ...init,
    headers: { "Content-Type": "application/json", ...init.headers },
    body: JSON.stringify(body),
  };
}

/* Token endpoints. They never send an access token, so they live below the auth modules. */

export function refreshTokens(refreshToken: string): Promise<TokenResponse> {
  const body: RefreshTokenRequest = { refresh_token: refreshToken };
  return request<TokenResponse>("/auth/refresh", jsonBody(body, { method: "POST" }));
}

export function createVisitorSession(slug: string, body: VisitorSessionRequest = {}): Promise<TokenResponse> {
  return request<TokenResponse>(`/c/${encodeURIComponent(slug)}/visitor`, jsonBody(body, { method: "POST" }));
}

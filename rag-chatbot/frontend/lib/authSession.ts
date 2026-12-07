import { refreshTokens } from "./http";
import type { AuthUser, CompanyPublic, TokenResponse } from "./types";

/** A signed-in session as kept in localStorage. */
export type StoredSession = {
  access_token: string;
  refresh_token: string;
  user: AuthUser;
  company: CompanyPublic | null;
};

export function toStoredSession(tokens: TokenResponse): StoredSession {
  return {
    access_token: tokens.access_token,
    refresh_token: tokens.refresh_token,
    user: tokens.user,
    company: tokens.company ?? null,
  };
}

export function readSession(key: string): StoredSession | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<StoredSession> | null;
    if (typeof parsed?.access_token !== "string" || typeof parsed.refresh_token !== "string" || !parsed.user) {
      return null;
    }
    return { company: null, ...parsed } as StoredSession;
  } catch {
    return null;
  }
}

export function writeSession(key: string, session: StoredSession) {
  try {
    window.localStorage.setItem(key, JSON.stringify(session));
  } catch {
    // Storage blocked: the session lasts for this page only via the caller's state.
  }
}

export function clearSession(key: string) {
  try {
    window.localStorage.removeItem(key);
  } catch {
    // Nothing stored to clear.
  }
}

const inFlight = new Map<string, Promise<unknown>>();

/**
 * Runs `task` once per key at a time; concurrent callers share its result.
 * Refresh tokens rotate on use, so two parallel refreshes would make the
 * second fail and needlessly sign the user out.
 */
export function singleFlight<T>(key: string, task: () => Promise<T>): Promise<T> {
  const running = inFlight.get(key) as Promise<T> | undefined;
  if (running) return running;
  const started = task().finally(() => inFlight.delete(key));
  inFlight.set(key, started);
  return started;
}

/**
 * Swaps the stored refresh token for a new pair. Resolves false when there is
 * no session or the server refuses the refresh token.
 */
export function refreshStoredSession(key: string, rejectedToken: string | null): Promise<boolean> {
  return singleFlight(`refresh:${key}`, async () => {
    const session = readSession(key);
    if (!session) return false;
    // Another request already refreshed after this one was sent: just retry.
    if (rejectedToken !== null && session.access_token !== rejectedToken) return true;
    try {
      writeSession(key, toStoredSession(await refreshTokens(session.refresh_token)));
      return true;
    } catch {
      return false;
    }
  });
}

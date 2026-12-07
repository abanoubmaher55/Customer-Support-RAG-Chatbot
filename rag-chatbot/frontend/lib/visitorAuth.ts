import {
  clearSession,
  readSession,
  refreshStoredSession,
  singleFlight,
  toStoredSession,
  writeSession,
  type StoredSession,
} from "./authSession";
import { createVisitorSession, type RequestAuth } from "./http";

/*
 * Customers never log in. Each company link gets its own guest session,
 * created on first visit and kept per slug so chats stay in PostgreSQL.
 */

function storageKey(slug: string) {
  return `gx-visitor-auth:${slug}`;
}

/** Returns this browser's visitor session for the company, creating one if needed. */
export function ensureVisitorSession(slug: string): Promise<StoredSession> {
  const existing = readSession(storageKey(slug));
  if (existing) return Promise.resolve(existing);

  // React may mount twice in development: share one creation, not two guests.
  return singleFlight(`visitor:${slug}`, async () => {
    const stored = readSession(storageKey(slug));
    if (stored) return stored;
    const session = toStoredSession(await createVisitorSession(slug));
    writeSession(storageKey(slug), session);
    return session;
  });
}

/** On 401: refresh the token pair; if that fails, start a new visitor session. */
export function visitorAuth(slug: string): RequestAuth {
  const key = storageKey(slug);
  return {
    accessToken: () => readSession(key)?.access_token ?? null,
    recover: (rejectedToken) =>
      singleFlight(`visitor-recover:${slug}`, async () => {
        if (await refreshStoredSession(key, rejectedToken)) return true;
        clearSession(key);
        try {
          await ensureVisitorSession(slug);
          return true;
        } catch {
          return false;
        }
      }),
  };
}

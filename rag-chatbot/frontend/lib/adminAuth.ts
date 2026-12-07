import { clearSession, readSession, refreshStoredSession, writeSession, type StoredSession } from "./authSession";
import type { RequestAuth } from "./http";

/*
 * Admin and Super Admin session storage for the :3001 app. Listeners hear
 * every sign-in and sign-out, from this tab or another one.
 */

const STORAGE_KEY = "gx-admin-auth";
const listeners = new Set<() => void>();

function notify() {
  for (const listener of listeners) listener();
}

export function readAdminSession(): StoredSession | null {
  return readSession(STORAGE_KEY);
}

export function saveAdminSession(session: StoredSession) {
  writeSession(STORAGE_KEY, session);
  notify();
}

export function clearAdminSession() {
  clearSession(STORAGE_KEY);
  notify();
}

/** Calls `listener` whenever the stored admin session changes. Returns the unsubscribe. */
export function subscribeAdminSession(listener: () => void): () => void {
  listeners.add(listener);
  const onStorage = (event: StorageEvent) => {
    if (event.key === STORAGE_KEY || event.key === null) listener();
  };
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", onStorage);
  };
}

/** On 401: refresh the token pair once; if that fails, the admin is signed out. */
export const adminAuth: RequestAuth = {
  accessToken: () => readSession(STORAGE_KEY)?.access_token ?? null,
  recover: async (rejectedToken) => {
    if (await refreshStoredSession(STORAGE_KEY, rejectedToken)) return true;
    clearAdminSession();
    return false;
  },
};

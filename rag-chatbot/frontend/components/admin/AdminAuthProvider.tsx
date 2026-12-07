"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { clearAdminSession, readAdminSession, saveAdminSession, subscribeAdminSession } from "../../lib/adminAuth";
import { ApiError, getMe, login as loginRequest, logout as logoutRequest } from "../../lib/api";
import { toStoredSession } from "../../lib/authSession";
import type { AuthUser, CompanyPublic } from "../../lib/types";

type AdminAuthState =
  | { status: "checking" }
  | { status: "signed-out" }
  | { status: "signed-in"; user: AuthUser; company: CompanyPublic | null };

type AdminAuth = AdminAuthState & {
  /** Rejects with ApiError: 401 bad credentials, 409 company needed, 403 inactive. */
  login: (email: string, password: string, companySlug?: string | null) => Promise<AuthUser>;
  logout: () => Promise<void>;
};

const AdminAuthContext = createContext<AdminAuth | null>(null);

function stateFromStorage(): AdminAuthState {
  const session = readAdminSession();
  return session ? { status: "signed-in", user: session.user, company: session.company } : { status: "signed-out" };
}

/** Admin and Super Admin sign-in for the :3001 app, kept in localStorage under gx-admin-auth. */
export function AdminAuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AdminAuthState>({ status: "checking" });

  // Confirm a stored session with the server before trusting it.
  useEffect(() => {
    const controller = new AbortController();
    const stored = readAdminSession();
    if (!stored) {
      setState({ status: "signed-out" });
      return;
    }

    getMe(controller.signal)
      .then((me) => {
        const current = readAdminSession();
        if (current) saveAdminSession({ ...current, user: me.user, company: me.company });
        setState({ status: "signed-in", user: me.user, company: me.company });
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
          // 401: the refresh failed too. 403: the account or company was deactivated.
          clearAdminSession();
          setState({ status: "signed-out" });
          return;
        }
        // Server unreachable: keep the stored session; each page shows its own error.
        setState(stateFromStorage());
      });

    return () => controller.abort();
  }, []);

  // Follow sign-ins and sign-outs from token expiry, this tab or another tab.
  useEffect(
    () =>
      subscribeAdminSession(() => {
        setState((current) => (current.status === "checking" ? current : stateFromStorage()));
      }),
    [],
  );

  const login = useCallback(async (email: string, password: string, companySlug?: string | null) => {
    const tokens = await loginRequest({ email, password, company_slug: companySlug?.trim() || null });
    saveAdminSession(toStoredSession(tokens));
    setState({ status: "signed-in", user: tokens.user, company: tokens.company ?? null });
    return tokens.user;
  }, []);

  const logout = useCallback(async () => {
    const session = readAdminSession();
    clearAdminSession();
    setState({ status: "signed-out" });
    if (session) {
      // Revoke the refresh token; signing out locally doesn't wait on the server.
      await logoutRequest(session.refresh_token).catch(() => undefined);
    }
  }, []);

  return <AdminAuthContext.Provider value={{ ...state, login, logout }}>{children}</AdminAuthContext.Provider>;
}

export function useAdminAuth() {
  const value = useContext(AdminAuthContext);
  if (!value) throw new Error("useAdminAuth must be used inside <AdminAuthProvider>.");
  return value;
}

/** Where each role lands after signing in. */
export function homeFor(user: AuthUser) {
  return user.role === "super_admin" ? "/super-admin" : "/admin";
}

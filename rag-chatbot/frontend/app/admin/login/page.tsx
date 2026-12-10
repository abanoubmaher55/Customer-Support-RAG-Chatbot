"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { homeFor, useAdminAuth } from "../../../components/admin/AdminAuthProvider";
import { FullScreenStatus } from "../../../components/admin/RoleGate";
import { Lockup } from "../../../components/Logo";
import { ThemeToggle } from "../../../components/ThemeToggle";
import { ApiError } from "../../../lib/api";
import type { AuthUser } from "../../../lib/types";

/** The page a company admin was sent away from, if it is a safe /admin page. */
function nextPathFor(user: AuthUser) {
  if (user.role !== "admin") return homeFor(user);
  const next = new URLSearchParams(window.location.search).get("next");
  const safe = next && /^\/admin(\/|$)/.test(next) && !next.startsWith("/admin/login");
  return safe ? next : homeFor(user);
}

export default function AdminLoginPage() {
  const auth = useAdminAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [companySlug, setCompanySlug] = useState("");
  const [needsCompany, setNeedsCompany] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Signed in already, or just now: go to this role's home.
  const signedInUser = auth.status === "signed-in" ? auth.user : null;
  useEffect(() => {
    if (signedInUser) router.replace(nextPathFor(signedInUser));
  }, [signedInUser, router]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      await auth.login(email.trim(), password, needsCompany ? companySlug : null);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 409) {
        // The email is an admin in more than one company: ask which.
        setNeedsCompany(true);
        setError("This email is an admin for more than one company. Enter the company's slug to continue.");
      } else {
        setError(caught instanceof ApiError ? caught.message : "Something went wrong while signing in.");
      }
      setSubmitting(false);
    }
  }

  if (auth.status === "checking") return <FullScreenStatus label="Checking your session…" />;
  if (auth.status === "signed-in") return <FullScreenStatus label="Signing you in…" />;

  const canSubmit = email.trim() !== "" && password !== "" && (!needsCompany || companySlug.trim() !== "") && !submitting;

  return (
    <div className="flex h-dvh flex-col bg-bg text-ink">
      <header className="flex shrink-0 items-center justify-between px-4 py-3 md:px-7 md:py-4">
        <Lockup section="Mission control" markSize={32} />
        <ThemeToggle />
      </header>

      <main className="flex flex-1 items-center justify-center overflow-y-auto px-4 pb-16">
        <div className="w-full max-w-[400px] animate-fade-up rounded-[28px] border border-line bg-surface p-6 sm:p-8">
          <h1 className="font-display text-2xl font-bold tracking-tight">Sign in</h1>
          <p className="mt-1 text-sm text-muted">For company admins and the platform super admin.</p>

          <form onSubmit={handleSubmit} className="mt-6 space-y-4" noValidate>
            <Field label="Email" htmlFor="login-email">
              <input
                id="login-email"
                type="email"
                autoComplete="username"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                className={INPUT}
                required
                autoFocus
              />
            </Field>
            <Field label="Password" htmlFor="login-password">
              <input
                id="login-password"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                className={INPUT}
                required
              />
            </Field>
            {needsCompany ? (
              <Field label="Company slug" htmlFor="login-company" hint="The part after the / in your company's chat link, e.g. acme.">
                <input
                  id="login-company"
                  autoComplete="organization"
                  spellCheck={false}
                  placeholder="acme"
                  value={companySlug}
                  onChange={(event) => setCompanySlug(event.target.value)}
                  className={INPUT}
                  autoFocus
                />
              </Field>
            ) : null}

            {error ? (
              <p role="alert" className="rounded-2xl bg-danger-soft px-4 py-2.5 text-sm leading-6 text-danger">
                {error}
              </p>
            ) : null}

            <button
              type="submit"
              disabled={!canSubmit}
              className="h-11 w-full rounded-full bg-accent text-sm font-semibold text-on-accent transition-all duration-200 hover:scale-[1.02] active:scale-[0.98] disabled:scale-100 disabled:bg-surface-2 disabled:text-muted"
            >
              {submitting ? "Signing in…" : "Sign in"}
            </button>
          </form>
        </div>
      </main>
    </div>
  );
}

const INPUT =
  "h-11 w-full rounded-full border border-line bg-surface-2 px-4 text-[15px] text-ink outline-none transition-colors placeholder:text-muted focus:border-accent focus:bg-surface";

function Field({ label, htmlFor, hint, children }: { label: string; htmlFor: string; hint?: string; children: ReactNode }) {
  return (
    <div>
      <label htmlFor={htmlFor} className="mb-1.5 block px-1 text-[13px] font-semibold text-ink-2">
        {label}
      </label>
      {children}
      {hint ? <p className="mt-1.5 px-1 text-xs text-muted">{hint}</p> : null}
    </div>
  );
}

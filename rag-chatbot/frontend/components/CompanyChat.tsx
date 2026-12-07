"use client";

import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import { ApiError, getCompanyPublic } from "../lib/api";
import type { CompanyPublic } from "../lib/types";
import { ensureVisitorSession } from "../lib/visitorAuth";
import { ChatPanel } from "./ChatPanel";
import { LogoMark } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";

type State =
  | { kind: "loading" }
  | { kind: "not-found" }
  | { kind: "error"; message: string }
  | { kind: "ready"; company: CompanyPublic };

/**
 * Opens a company's chat with no login: looks the company up, makes sure
 * this browser has a visitor session for it, then shows the chat.
 */
export function CompanyChat({ slug }: { slug: string }) {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setState({ kind: "loading" });

    (async () => {
      try {
        const company = await getCompanyPublic(slug, controller.signal);
        await ensureVisitorSession(slug);
        if (!controller.signal.aborted) setState({ kind: "ready", company });
      } catch (error) {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status === 404) {
          setState({ kind: "not-found" });
        } else {
          setState({
            kind: "error",
            message: error instanceof ApiError ? error.message : "Something went wrong while opening this chat.",
          });
        }
      }
    })();

    return () => controller.abort();
  }, [slug, attempt]);

  if (state.kind === "ready") return <ChatPanel company={state.company} />;

  if (state.kind === "not-found") {
    return (
      <CenteredScreen title="Company not found or inactive">
        <p>
          There&apos;s no active support chat at <span className="font-semibold text-ink">/c/{slug}</span>. Check the link
          you were given, or ask the company for a new one.
        </p>
        <Link href="/" className="mt-6 inline-flex h-10 items-center rounded-full border border-line px-4 text-[13px] text-ink-2 transition-colors hover:border-line-strong hover:text-ink">
          Go to the start page
        </Link>
      </CenteredScreen>
    );
  }

  if (state.kind === "error") {
    return (
      <CenteredScreen title="This chat couldn't open">
        <p role="alert">{state.message}</p>
        <button
          type="button"
          onClick={() => setAttempt((value) => value + 1)}
          className="mt-6 inline-flex h-10 items-center rounded-full bg-accent px-5 text-[13px] font-semibold text-on-accent transition-transform hover:scale-105 active:scale-95"
        >
          Try again
        </button>
      </CenteredScreen>
    );
  }

  return (
    <div className="flex h-dvh items-center justify-center bg-bg">
      <p role="status" className="flex animate-shimmer flex-col items-center gap-4 text-[15px] text-muted">
        <LogoMark size={44} />
        Opening chat…
      </p>
    </div>
  );
}

export function CenteredScreen({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex h-dvh flex-col bg-bg text-ink">
      <header className="flex shrink-0 justify-end px-4 py-3 md:px-7 md:py-4">
        <ThemeToggle />
      </header>
      <main className="flex flex-1 flex-col items-center justify-center px-6 pb-20 text-center">
        <span aria-hidden="true" className="mb-6 animate-fade-up">
          <LogoMark size={48} />
        </span>
        <h1 className="max-w-xl animate-fade-up font-display text-[26px] font-bold leading-tight tracking-tight [animation-delay:80ms] sm:text-[32px]">
          {title}
        </h1>
        <div className="mt-3 flex max-w-md animate-fade-up flex-col items-center text-[15px] leading-6 text-muted [animation-delay:160ms]">
          {children}
        </div>
      </main>
    </div>
  );
}

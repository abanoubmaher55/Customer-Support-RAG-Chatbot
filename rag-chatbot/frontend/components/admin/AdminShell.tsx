"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { Lockup } from "../Logo";
import { chatLinkFor } from "../../lib/config";
import { ThemeToggle } from "../ThemeToggle";
import { useAdminAuth } from "./AdminAuthProvider";
import { CopyLinkButton } from "./CopyLinkButton";
import { RANGE_OPTIONS, useAnalytics } from "./AnalyticsProvider";

const NAV = [
  { href: "/admin", label: "Overview", title: "Overview", description: "Activity and knowledge at a glance", ranged: true },
  { href: "/admin/analytics", label: "Questions", title: "Question analysis", description: "What customers ask, and what we miss", ranged: true },
  { href: "/admin/knowledge", label: "Knowledge", title: "Knowledge base", description: "The documents Gradient X answers from", ranged: false },
  { href: "/admin/conversations", label: "Conversations", title: "Customer conversations", description: "Browse full support threads for your company", ranged: false },
];

export function AdminShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const active = NAV.find((item) => item.href === pathname) ?? NAV[0];
  const auth = useAdminAuth();
  // RoleGate renders the shell only for a signed-in company admin.
  const company = auth.status === "signed-in" ? auth.company : null;
  const adminName = auth.status === "signed-in" ? auth.user.full_name : "";

  return (
    <div className="flex h-dvh flex-col bg-bg text-ink">
      <header className="flex shrink-0 animate-fade-in flex-wrap items-center justify-between gap-3 px-4 py-3 md:px-7 md:py-4">
        <Link href="/admin" className="min-w-0 rounded-xl" aria-label={`${company?.name ?? "Mission control"}, overview`}>
          <Lockup section={company?.name ?? "Mission control"} markSize={32} />
        </Link>
        <div className="flex flex-wrap items-center gap-2">
          <nav className="flex gap-2" aria-label="Admin sections">
            {NAV.map((item) => {
              const current = item.href === active.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={current ? "page" : undefined}
                  className={`inline-flex h-10 items-center rounded-full border px-4 text-[13px] transition-colors duration-200 ${
                    current
                      ? "border-ink bg-ink font-semibold text-bg"
                      : "border-line text-ink-2 hover:border-line-strong hover:text-ink"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
          {company ? <CopyLinkButton url={chatLinkFor(company.slug)} /> : null}
          <span className="hidden max-w-40 truncate pl-1 text-[13px] text-ink-2 xl:inline" title={auth.status === "signed-in" ? auth.user.email : undefined}>
            {adminName}
          </span>
          <button
            type="button"
            onClick={() => void auth.logout()}
            className="inline-flex h-10 items-center rounded-full border border-line px-4 text-[13px] text-ink-2 transition-colors hover:border-line-strong hover:text-ink"
          >
            Sign out
          </button>
          <ThemeToggle />
        </div>
      </header>

      <main className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto w-full max-w-[1220px] px-4 pb-10 pt-2 md:px-7">
          <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
            <div key={active.href} className="animate-fade-up">
              <h1 className="font-display text-2xl font-bold tracking-tight">{active.title}</h1>
              <p className="mt-1 text-sm text-muted">{active.description}</p>
            </div>
            {active.ranged ? <Filters /> : null}
          </div>
          {active.ranged ? <SampleDataNotice /> : null}
          {children}
        </div>
      </main>
    </div>
  );
}

function Filters() {
  const { days, setDays, loading, refresh } = useAnalytics();

  return (
    <div className="flex items-center gap-2">
      <div role="radiogroup" aria-label="Date range" className="relative flex rounded-full border border-line bg-surface p-1">
        <span
          aria-hidden="true"
          className="absolute inset-y-1 left-1 w-[calc((100%-0.5rem)/3)] rounded-full bg-ink transition-transform duration-300 ease-out-soft"
          style={{ transform: `translateX(${RANGE_OPTIONS.indexOf(days) * 100}%)` }}
        />
        {RANGE_OPTIONS.map((option) => (
          <button
            key={option}
            type="button"
            role="radio"
            aria-checked={option === days}
            onClick={() => setDays(option)}
            className={`relative z-10 h-8 w-20 rounded-full text-[13px] transition-colors duration-300 ${
              option === days ? "font-semibold text-bg" : "text-ink-2 hover:text-ink"
            }`}
          >
            {option} days
          </button>
        ))}
      </div>
      <button
        type="button"
        onClick={refresh}
        aria-label="Refresh data"
        className="flex h-10 w-10 items-center justify-center rounded-full border border-line bg-surface text-ink-2 transition-colors hover:border-line-strong hover:text-ink"
      >
        <span className={loading ? "animate-spin-slow" : ""}>
          <RefreshIcon />
        </span>
      </button>
    </div>
  );
}

function SampleDataNotice() {
  const { source, sampleReason, refresh } = useAnalytics();
  if (source !== "sample") return null;

  return (
    <div
      role="status"
      className="mb-5 flex animate-fade-up items-start gap-3 rounded-[22px] border border-line bg-surface px-4 py-3 text-sm leading-6"
    >
      <span className="mt-0.5 shrink-0 text-accent" aria-hidden="true">
        <InfoIcon />
      </span>
      <p className="text-ink-2">
        <span className="font-semibold text-ink">Showing sample data.</span> {sampleReason} The charts switch to live
        numbers as soon as it loads. Document counts are always live.{" "}
        <button type="button" onClick={refresh} className="font-semibold text-accent-text underline underline-offset-4">
          Try again
        </button>
      </p>
    </div>
  );
}

function RefreshIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true" className="block">
      <path
        d="M13 8a5 5 0 11-1.5-3.55M13 2.5v2.5h-2.5"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function InfoIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <circle cx="8" cy="8" r="6" stroke="currentColor" strokeWidth="1.4" />
      <path d="M8 7.2v3.6M8 5.2v.1" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
}

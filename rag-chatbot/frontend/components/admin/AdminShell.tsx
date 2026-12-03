"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { LogoMark, Wordmark } from "../Logo";
import { RANGE_OPTIONS, useAnalytics } from "./AnalyticsProvider";

const NAV = [
  {
    href: "/admin",
    label: "Dashboard",
    description: "Activity at a glance",
    icon: DashboardIcon,
  },
  {
    href: "/admin/analytics",
    label: "Analytics",
    description: "What customers ask",
    icon: AnalyticsIcon,
  },
];

export function AdminShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const active = NAV.find((item) => item.href === pathname) ?? NAV[0];

  return (
    <div className="flex h-dvh bg-canvas text-ink">
      <aside className="hidden w-60 shrink-0 animate-fade-in flex-col border-r border-line px-3 py-4 md:flex">
        <Brand />
        <nav className="mt-6 space-y-1" aria-label="Admin">
          {NAV.map((item) => (
            <NavLink key={item.href} item={item} active={item.href === active.href} />
          ))}
        </nav>
        <p className="mt-auto px-3 text-xs leading-5 text-muted">
          Customer support assistant
          <br />
          admin console
        </p>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="shrink-0 border-b border-line bg-canvas/80 px-5 backdrop-blur md:px-8">
          <div className="flex items-center justify-between gap-3 py-3 md:hidden">
            <Brand />
            <nav className="flex gap-1" aria-label="Admin">
              {NAV.map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={item.href === active.href ? "page" : undefined}
                  className={`rounded-full px-3 py-1.5 text-sm transition-colors ${
                    item.href === active.href ? "bg-white text-ink shadow-sm" : "text-ink-2 hover:text-ink"
                  }`}
                >
                  {item.label}
                </Link>
              ))}
            </nav>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3 py-4">
            <div key={active.href} className="animate-fade-up">
              <h1 className="text-xl font-semibold tracking-tight">{active.label}</h1>
              <p className="text-sm text-muted">{active.description}</p>
            </div>
            <Filters />
          </div>
        </header>

        <main className="min-h-0 flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-6xl px-5 py-6 md:px-8">
            <SampleDataNotice />
            {children}
          </div>
        </main>
      </div>
    </div>
  );
}

function Brand() {
  return (
    <Link href="/admin" className="group flex items-center gap-2 px-3">
      <LogoMark size={28} className="transition-transform duration-300 group-hover:-rotate-6 group-hover:scale-105" />
      <Wordmark suffix="Admin" />
    </Link>
  );
}

function NavLink({ item, active }: { item: (typeof NAV)[number]; active: boolean }) {
  const Icon = item.icon;
  return (
    <Link
      href={item.href}
      aria-current={active ? "page" : undefined}
      className={`group relative flex items-center gap-3 rounded-xl px-3 py-2 text-sm transition-colors duration-200 ${
        active ? "bg-white text-ink shadow-[0_1px_2px_rgba(28,25,21,0.06)]" : "text-ink-2 hover:bg-white/60 hover:text-ink"
      }`}
    >
      <span
        aria-hidden="true"
        className={`absolute left-0 top-1/2 h-4 w-[3px] -translate-y-1/2 rounded-full bg-brand transition-all duration-300 ${
          active ? "opacity-100" : "scale-y-0 opacity-0"
        }`}
      />
      <span className="transition-transform duration-200 group-hover:scale-110">
        <Icon />
      </span>
      {item.label}
    </Link>
  );
}

function Filters() {
  const { days, setDays, loading, refresh } = useAnalytics();

  return (
    <div className="flex items-center gap-2">
      <div
        role="radiogroup"
        aria-label="Date range"
        className="relative flex rounded-full border border-line bg-white p-1"
      >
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
            className={`relative z-10 w-20 rounded-full py-1.5 text-sm transition-colors duration-300 ${
              option === days ? "text-white" : "text-ink-2 hover:text-ink"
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
        className="flex h-9 w-9 items-center justify-center rounded-full border border-line bg-white text-ink-2 transition-colors hover:text-ink"
      >
        <span className={loading ? "animate-spin-slow" : ""}>
          <RefreshIcon />
        </span>
      </button>
    </div>
  );
}

function SampleDataNotice() {
  const { source } = useAnalytics();
  if (source !== "sample") return null;

  return (
    <div
      role="status"
      className="mb-6 flex animate-fade-up items-start gap-3 rounded-2xl border border-[#f1dcae] bg-[#fffaf0] px-4 py-3 text-sm leading-6"
    >
      <span className="mt-0.5 shrink-0 text-[#b07800]" aria-hidden="true">
        <InfoIcon />
      </span>
      <p className="text-ink-2">
        <span className="font-medium text-ink">Showing sample data.</span> The backend doesn&apos;t
        serve <code className="rounded bg-white px-1 py-0.5 text-[13px]">GET /admin/analytics</code>{" "}
        yet. Once it does, these charts switch to live numbers automatically.
      </p>
    </div>
  );
}

function DashboardIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <rect x="2" y="2" width="5" height="6" rx="1.5" stroke="currentColor" strokeWidth="1.4" />
      <rect x="9" y="2" width="5" height="3.5" rx="1.5" stroke="currentColor" strokeWidth="1.4" />
      <rect x="2" y="10" width="5" height="4" rx="1.5" stroke="currentColor" strokeWidth="1.4" />
      <rect x="9" y="7.5" width="5" height="6.5" rx="1.5" stroke="currentColor" strokeWidth="1.4" />
    </svg>
  );
}

function AnalyticsIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M2.5 13.5h11" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
      <path d="M4.5 11V8M8 11V4M11.5 11V6.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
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

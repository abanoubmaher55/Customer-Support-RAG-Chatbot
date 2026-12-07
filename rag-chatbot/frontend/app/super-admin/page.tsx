"use client";

import { useEffect, useState } from "react";
import { useAdminAuth } from "../../components/admin/AdminAuthProvider";
import { CopyLinkButton } from "../../components/admin/CopyLinkButton";
import { StatusBadge } from "../../components/admin/StatusBadge";
import { Lockup } from "../../components/Logo";
import { CompanyAdminsDialog } from "../../components/superadmin/CompanyAdminsDialog";
import { CreateCompanyDialog } from "../../components/superadmin/CreateCompanyDialog";
import { ThemeToggle } from "../../components/ThemeToggle";
import { ApiError, listCompanies, updateCompany } from "../../lib/api";
import { chatLinkFor } from "../../lib/config";
import { formatCount } from "../../lib/format";
import type { CompanyDetail } from "../../lib/types";

type Load = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; companies: CompanyDetail[] };

function errorText(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

const dateFormat = new Intl.DateTimeFormat("en", { dateStyle: "medium" });

export default function SuperAdminPage() {
  const auth = useAdminAuth();
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [creating, setCreating] = useState(false);
  const [adminsOpen, setAdminsOpen] = useState(false);
  const [adminsCompany, setAdminsCompany] = useState<CompanyDetail | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ kind: "error" | "ok"; text: string } | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    listCompanies(controller.signal)
      .then((response) => setLoad({ status: "ready", companies: response.companies }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setLoad({ status: "error", message: errorText(error, "Companies couldn't be loaded.") });
      });
    return () => controller.abort();
  }, [attempt]);

  function patchCompany(companyId: string, change: (company: CompanyDetail) => CompanyDetail) {
    setLoad((current) =>
      current.status === "ready"
        ? { ...current, companies: current.companies.map((company) => (company.id === companyId ? change(company) : company)) }
        : current,
    );
  }

  async function toggleActive(company: CompanyDetail) {
    setBusyId(company.id);
    setNotice(null);
    try {
      const updated = await updateCompany(company.id, { is_active: !company.is_active });
      patchCompany(company.id, () => updated);
      setNotice({
        kind: "ok",
        text: updated.is_active
          ? `${updated.name} is active again: its chat link and admin sign-in work.`
          : `${updated.name} is inactive: its chat link shows “not found” and its admins can't sign in.`,
      });
    } catch (error) {
      setNotice({ kind: "error", text: errorText(error, "That change wasn't saved.") });
    } finally {
      setBusyId(null);
    }
  }

  function openAdmins(company: CompanyDetail) {
    setAdminsCompany(company);
    setAdminsOpen(true);
  }

  const name = auth.status === "signed-in" ? auth.user.full_name : "";
  const companies = load.status === "ready" ? load.companies : [];

  return (
    <div className="flex h-dvh flex-col bg-bg text-ink">
      <header className="flex shrink-0 animate-fade-in flex-wrap items-center justify-between gap-3 px-4 py-3 md:px-7 md:py-4">
        <Lockup section="Platform super admin" markSize={32} />
        <div className="flex items-center gap-2">
          <span className="hidden max-w-48 truncate pr-1 text-[13px] text-ink-2 sm:inline" title={auth.status === "signed-in" ? auth.user.email : undefined}>
            {name}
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
            <div className="animate-fade-up">
              <h1 className="font-display text-2xl font-bold tracking-tight">Companies</h1>
              <p className="mt-1 text-sm text-muted">Every company on the platform, its chat link and its admins</p>
            </div>
            <button
              type="button"
              onClick={() => setCreating(true)}
              className="inline-flex h-10 animate-fade-up items-center gap-2 rounded-full bg-accent px-4 text-[13px] font-semibold text-on-accent transition-transform hover:scale-105 active:scale-95"
            >
              <span aria-hidden="true" className="text-base leading-none">+</span> New company
            </button>
          </div>

          {notice ? (
            <p
              role={notice.kind === "error" ? "alert" : "status"}
              className={`mb-4 animate-fade-up rounded-[22px] border px-4 py-3 text-sm leading-6 ${
                notice.kind === "error" ? "border-danger text-danger" : "border-line bg-surface text-ink-2"
              }`}
            >
              {notice.text}
            </p>
          ) : null}

          <section aria-label="Companies" className="animate-fade-up overflow-hidden rounded-[28px] border border-line bg-surface [animation-delay:80ms]">
            {load.status === "loading" ? (
              <div className="space-y-2 p-5" aria-busy="true" aria-label="Loading companies">
                {[0, 1, 2].map((index) => (
                  <div key={index} className="h-14 animate-pulse rounded-2xl bg-surface-2" />
                ))}
              </div>
            ) : load.status === "error" ? (
              <div className="px-5 py-10 text-center text-sm text-ink-2">
                <p role="alert">{load.message}</p>
                <button type="button" onClick={() => setAttempt((n) => n + 1)} className="mt-2 font-semibold text-accent-text underline underline-offset-4">
                  Try again
                </button>
              </div>
            ) : companies.length === 0 ? (
              <div className="px-5 py-12 text-center">
                <p className="font-display text-base font-bold text-ink">No companies yet</p>
                <p className="mt-1 text-sm text-muted">Create one to get its chat link, then add its admins.</p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[900px] text-sm">
                  <thead>
                    <tr className="border-b border-line text-left text-xs text-ink-2">
                      <th scope="col" className="py-3 pl-5 pr-4 font-medium">Company</th>
                      <th scope="col" className="py-3 pr-4 font-medium">Chat link</th>
                      <th scope="col" className="py-3 pr-4 text-right font-medium">Admins</th>
                      <th scope="col" className="py-3 pr-4 text-right font-medium">Visitors</th>
                      <th scope="col" className="py-3 pr-4 text-right font-medium">Documents</th>
                      <th scope="col" className="py-3 pr-4 font-medium">Status</th>
                      <th scope="col" className="py-3 pr-5 text-right font-medium">
                        <span className="sr-only">Actions</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {companies.map((company, index) => (
                      <tr
                        key={company.id}
                        className="animate-fade-in border-b border-line/60 last:border-0"
                        style={{ animationDelay: `${index * 30}ms` }}
                      >
                        <td className="py-3 pl-5 pr-4">
                          <span className="flex items-center gap-2.5">
                            <span
                              aria-hidden="true"
                              className="h-3 w-3 shrink-0 rounded-full border border-line"
                              style={{ background: company.primary_color ?? "var(--color-surface-2)" }}
                            />
                            <span className="min-w-0">
                              <span className={`block truncate font-semibold ${company.is_active ? "text-ink" : "text-muted"}`}>{company.name}</span>
                              <span className="block text-xs text-muted">Created {dateFormat.format(new Date(company.created_at))}</span>
                            </span>
                          </span>
                        </td>
                        <td className="py-3 pr-4">
                          <span className="flex items-center gap-2">
                            <code className="rounded-full bg-surface-2 px-2.5 py-1 text-xs text-ink-2">/c/{company.slug}</code>
                            <CopyLinkButton url={chatLinkFor(company.slug)} label="Copy" compact />
                          </span>
                        </td>
                        <td className="tabular py-3 pr-4 text-right">{formatCount(company.admin_count)}</td>
                        <td className="tabular py-3 pr-4 text-right">{formatCount(company.customer_count)}</td>
                        <td className="tabular py-3 pr-4 text-right">{formatCount(company.document_count)}</td>
                        <td className="py-3 pr-4">
                          <StatusBadge status={company.is_active ? "good" : "warning"} label={company.is_active ? "Active" : "Inactive"} />
                        </td>
                        <td className="py-3 pr-5">
                          <span className="flex justify-end gap-2">
                            <button
                              type="button"
                              onClick={() => openAdmins(company)}
                              aria-label={`Manage ${company.name} admins`}
                              className="h-8 rounded-full border border-line px-3 text-[13px] text-ink transition-colors hover:border-line-strong"
                            >
                              Admins
                            </button>
                            <button
                              type="button"
                              onClick={() => void toggleActive(company)}
                              disabled={busyId !== null}
                              aria-label={`${company.is_active ? "Deactivate" : "Activate"} ${company.name}`}
                              className="h-8 w-[96px] rounded-full border border-line text-[13px] text-ink-2 transition-colors hover:border-line-strong hover:text-ink disabled:opacity-50"
                            >
                              {busyId === company.id ? "Saving…" : company.is_active ? "Deactivate" : "Activate"}
                            </button>
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      </main>

      <CreateCompanyDialog
        open={creating}
        onClose={() => setCreating(false)}
        onCreated={(company) => {
          setLoad((current) => (current.status === "ready" ? { ...current, companies: [company, ...current.companies] } : current));
          setNotice({ kind: "ok", text: `${company.name} is ready at ${chatLinkFor(company.slug)}. Add its admins next.` });
        }}
      />
      <CompanyAdminsDialog
        open={adminsOpen}
        company={adminsCompany}
        onClose={() => setAdminsOpen(false)}
        onCountChange={(companyId, adminCount) => patchCompany(companyId, (company) => ({ ...company, admin_count: adminCount }))}
      />
    </div>
  );
}

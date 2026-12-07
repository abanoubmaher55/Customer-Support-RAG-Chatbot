"use client";

import { useEffect, useState, type FormEvent } from "react";
import { ApiError, createCompanyAdmin, listCompanyAdmins, updateCompanyAdmin } from "../../lib/api";
import { formatRelative } from "../../lib/format";
import type { AuthUser, CompanyDetail } from "../../lib/types";
import { FIELD_INPUT, Field, Modal, PrimaryButton } from "../admin/Modal";
import { StatusBadge } from "../admin/StatusBadge";

type Props = {
  open: boolean;
  /** Kept while the dialog animates closed. */
  company: CompanyDetail | null;
  onClose: () => void;
  /** Tells the companies table how many admins this company has now. */
  onCountChange: (companyId: string, adminCount: number) => void;
};

function errorText(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

/** A company's admins: add more, or switch one off and on. */
export function CompanyAdminsDialog({ open, company, onClose, onCountChange }: Props) {
  const companyId = open ? (company?.id ?? null) : null;
  const [admins, setAdmins] = useState<AuthUser[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [rowError, setRowError] = useState<string | null>(null);

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [adding, setAdding] = useState(false);
  const [addError, setAddError] = useState<string | null>(null);
  const [added, setAdded] = useState<string | null>(null);

  useEffect(() => {
    setFullName("");
    setEmail("");
    setPassword("");
    setAddError(null);
    setAdded(null);
    setRowError(null);
  }, [companyId]);

  useEffect(() => {
    if (!companyId) return;
    const controller = new AbortController();
    setAdmins(null);
    setLoadError(null);
    listCompanyAdmins(companyId, controller.signal)
      .then((response) => setAdmins(response.admins))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setLoadError(errorText(error, "The admins couldn't be loaded."));
      });
    return () => controller.abort();
  }, [companyId, attempt]);

  const passwordProblem = password !== "" && password.length < 8 ? "At least 8 characters." : null;
  const canAdd = fullName.trim() !== "" && /\S+@\S+\.\S+/.test(email.trim()) && password.length >= 8 && !adding;

  async function addAdmin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!companyId || !canAdd) return;
    setAdding(true);
    setAddError(null);
    setAdded(null);
    try {
      const admin = await createCompanyAdmin(companyId, { full_name: fullName.trim(), email: email.trim(), password });
      const next = [...(admins ?? []), admin];
      setAdmins(next);
      onCountChange(companyId, next.length);
      setAdded(`${admin.full_name} can now sign in with ${admin.email}.`);
      setFullName("");
      setEmail("");
      setPassword("");
    } catch (error) {
      setAddError(errorText(error, "The admin couldn't be added."));
    } finally {
      setAdding(false);
    }
  }

  async function toggleActive(admin: AuthUser) {
    setBusyId(admin.id);
    setRowError(null);
    setAdded(null);
    try {
      const updated = await updateCompanyAdmin(admin.id, { is_active: !admin.is_active });
      setAdmins((current) => current?.map((item) => (item.id === updated.id ? updated : item)) ?? null);
    } catch (error) {
      setRowError(errorText(error, "That change wasn't saved."));
    } finally {
      setBusyId(null);
    }
  }

  return (
    <Modal
      open={open && company !== null}
      onClose={onClose}
      locked={adding}
      width="lg"
      title={company ? `${company.name} admins` : "Admins"}
      description="Each admin sees this company's dashboard, knowledge base and customer conversations."
    >
      <section aria-label="Current admins">
        {loadError ? (
          <div className="rounded-2xl border border-line px-4 py-5 text-center text-sm text-ink-2">
            <p role="alert">{loadError}</p>
            <button type="button" onClick={() => setAttempt((n) => n + 1)} className="mt-1 font-semibold text-accent-text underline underline-offset-4">
              Try again
            </button>
          </div>
        ) : admins === null ? (
          <div className="space-y-2" aria-busy="true" aria-label="Loading admins">
            {[0, 1].map((index) => (
              <div key={index} className="h-14 animate-pulse rounded-2xl bg-surface-2" />
            ))}
          </div>
        ) : admins.length === 0 ? (
          <p className="rounded-2xl border border-dashed border-line-strong px-4 py-5 text-center text-sm text-muted">
            No admins yet. Add the first one below.
          </p>
        ) : (
          <ul className="divide-y divide-line rounded-2xl border border-line">
            {admins.map((admin) => (
              <li key={admin.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
                <div className="min-w-0 flex-1">
                  <p className={`truncate text-sm font-semibold ${admin.is_active ? "text-ink" : "text-muted"}`}>{admin.full_name}</p>
                  <p className="truncate text-xs text-ink-2">
                    {admin.email} · {admin.last_login_at ? `last signed in ${formatRelative(admin.last_login_at)}` : "never signed in"}
                  </p>
                </div>
                <StatusBadge status={admin.is_active ? "good" : "warning"} label={admin.is_active ? "Active" : "Inactive"} />
                <button
                  type="button"
                  onClick={() => void toggleActive(admin)}
                  disabled={busyId !== null}
                  aria-label={`${admin.is_active ? "Deactivate" : "Activate"} ${admin.full_name}`}
                  className="h-8 rounded-full border border-line px-3 text-[13px] text-ink-2 transition-colors hover:border-line-strong hover:text-ink disabled:opacity-50"
                >
                  {busyId === admin.id ? "Saving…" : admin.is_active ? "Deactivate" : "Activate"}
                </button>
              </li>
            ))}
          </ul>
        )}
        {rowError ? (
          <p role="alert" className="mt-2 text-sm text-danger">
            {rowError}
          </p>
        ) : null}
      </section>

      <form onSubmit={addAdmin} className="mt-6 border-t border-line pt-5" noValidate>
        <h3 className="font-display text-base font-bold tracking-tight text-ink">Add an admin</h3>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <Field label="Full name" htmlFor="admin-name">
            <input id="admin-name" value={fullName} maxLength={120} onChange={(event) => setFullName(event.target.value)} className={FIELD_INPUT} autoComplete="off" />
          </Field>
          <Field label="Email" htmlFor="admin-email">
            <input id="admin-email" type="email" value={email} maxLength={255} onChange={(event) => setEmail(event.target.value)} className={FIELD_INPUT} autoComplete="off" />
          </Field>
          <div className="sm:col-span-2">
            <Field label="Temporary password" htmlFor="admin-password" error={passwordProblem} hint="At least 8 characters. Share it with the admin privately.">
              <input
                id="admin-password"
                type="password"
                value={password}
                maxLength={256}
                onChange={(event) => setPassword(event.target.value)}
                aria-invalid={passwordProblem ? true : undefined}
                aria-describedby={passwordProblem ? "admin-password-error" : undefined}
                className={FIELD_INPUT}
                autoComplete="new-password"
              />
            </Field>
          </div>
        </div>

        {addError ? (
          <p role="alert" className="mt-3 rounded-2xl bg-danger-soft px-4 py-2.5 text-sm leading-6 text-danger">
            {addError}
          </p>
        ) : added ? (
          <p role="status" className="mt-3 rounded-2xl border border-line px-4 py-2.5 text-sm leading-6 text-ink-2">
            {added}
          </p>
        ) : null}

        <div className="mt-4 flex justify-end">
          <PrimaryButton busy={adding} busyLabel="Adding…" disabled={!canAdd}>
            Add admin
          </PrimaryButton>
        </div>
      </form>
    </Modal>
  );
}

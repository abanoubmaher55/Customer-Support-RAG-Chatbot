"use client";

import { useEffect, useState, type FormEvent } from "react";
import { ApiError, createCompany } from "../../lib/api";
import { chatLinkFor } from "../../lib/config";
import { RESERVED_SLUGS, slugify, SLUG_PATTERN } from "../../lib/slug";
import type { CompanyDetail } from "../../lib/types";
import { FIELD_INPUT, Field, Modal, PrimaryButton } from "../admin/Modal";

const HEX = /^#[0-9a-fA-F]{6}$/;
const DEFAULT_COLOR = "#2563EB";

type Props = {
  open: boolean;
  onClose: () => void;
  onCreated: (company: CompanyDetail) => void;
};

export function CreateCompanyDialog({ open, onClose, onCreated }: Props) {
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  // The slug follows the name until someone edits it by hand.
  const [slugEdited, setSlugEdited] = useState(false);
  const [welcome, setWelcome] = useState("");
  const [useColor, setUseColor] = useState(false);
  const [color, setColor] = useState(DEFAULT_COLOR);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setName("");
    setSlug("");
    setSlugEdited(false);
    setWelcome("");
    setUseColor(false);
    setColor(DEFAULT_COLOR);
    setSaving(false);
    setError(null);
  }, [open]);

  const slugProblem =
    slug === ""
      ? null
      : slug.length < 2
        ? "At least 2 characters."
        : !SLUG_PATTERN.test(slug)
          ? "Lowercase letters and numbers, in words joined by single hyphens."
          : RESERVED_SLUGS.has(slug)
            ? "This name is used by the site itself. Pick another."
            : null;
  const colorProblem = useColor && !HEX.test(color) ? "Use a 6-digit hex colour like #2563EB." : null;
  const canSave = name.trim() !== "" && slug !== "" && !slugProblem && !colorProblem && !saving;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canSave) return;
    setSaving(true);
    setError(null);
    try {
      const company = await createCompany({
        name: name.trim(),
        slug,
        welcome_message: welcome.trim() || null,
        primary_color: useColor ? color : null,
      });
      onCreated(company);
      onClose();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The company couldn't be created.");
      setSaving(false);
    }
  }

  return (
    <Modal open={open} onClose={onClose} locked={saving} title="New company" description="Its admins can sign in once you add them.">
      <form onSubmit={handleSubmit} className="space-y-4" noValidate>
        <Field label="Name" htmlFor="company-name">
          <input
            id="company-name"
            value={name}
            maxLength={150}
            onChange={(event) => {
              setName(event.target.value);
              if (!slugEdited) setSlug(slugify(event.target.value).slice(0, 80));
            }}
            placeholder="Acme Support"
            className={FIELD_INPUT}
          />
        </Field>

        <Field
          label="Slug"
          htmlFor="company-slug"
          error={slugProblem}
          hint={slug ? <>Chat link: {chatLinkFor(slug)}</> : "Filled in from the name; you can change it. It can't be changed later."}
        >
          <input
            id="company-slug"
            value={slug}
            maxLength={80}
            spellCheck={false}
            autoComplete="off"
            aria-invalid={slugProblem ? true : undefined}
            aria-describedby={slugProblem ? "company-slug-error" : undefined}
            onChange={(event) => {
              setSlugEdited(true);
              setSlug(event.target.value.toLowerCase().replace(/\s+/g, "-"));
            }}
            placeholder="acme"
            className={FIELD_INPUT}
          />
        </Field>

        <Field label="Welcome message (optional)" htmlFor="company-welcome" hint="The greeting customers see first. Defaults to “How can I help you today?”">
          <textarea
            id="company-welcome"
            value={welcome}
            maxLength={1000}
            rows={2}
            onChange={(event) => setWelcome(event.target.value)}
            placeholder="Welcome to Acme support!"
            className="w-full resize-none rounded-[20px] border border-line bg-surface-2 px-4 py-2.5 text-[15px] leading-6 text-ink outline-none transition-colors placeholder:text-muted focus:border-accent focus:bg-surface"
          />
        </Field>

        <div>
          <label className="flex items-center gap-2 px-1 text-[13px] font-semibold text-ink-2">
            <input type="checkbox" checked={useColor} onChange={(event) => setUseColor(event.target.checked)} className="h-4 w-4 accent-[var(--color-accent)]" />
            Brand colour (optional)
          </label>
          {useColor ? (
            <div className="mt-2 flex items-center gap-2">
              <input
                type="color"
                aria-label="Pick brand colour"
                value={HEX.test(color) ? color : DEFAULT_COLOR}
                onChange={(event) => setColor(event.target.value.toUpperCase())}
                className="h-11 w-11 shrink-0 cursor-pointer rounded-full border border-line bg-surface-2 p-1"
              />
              <input
                id="company-color"
                aria-label="Brand colour hex"
                value={color}
                maxLength={7}
                spellCheck={false}
                aria-invalid={colorProblem ? true : undefined}
                onChange={(event) => setColor(event.target.value.trim())}
                className={FIELD_INPUT}
              />
            </div>
          ) : null}
          {colorProblem ? <p className="mt-1.5 px-1 text-xs text-danger">{colorProblem}</p> : null}
        </div>

        {error ? (
          <p role="alert" className="rounded-2xl bg-danger-soft px-4 py-2.5 text-sm leading-6 text-danger">
            {error}
          </p>
        ) : null}

        <div className="flex justify-end gap-2 pt-1">
          <button
            type="button"
            onClick={onClose}
            disabled={saving}
            className="h-11 rounded-full border border-line px-5 text-sm font-semibold text-ink transition-colors hover:bg-surface-2 disabled:opacity-50"
          >
            Cancel
          </button>
          <PrimaryButton busy={saving} busyLabel="Creating…" disabled={!canSave}>
            Create company
          </PrimaryButton>
        </div>
      </form>
    </Modal>
  );
}

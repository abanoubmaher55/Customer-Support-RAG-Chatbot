"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { slugify } from "../lib/slug";
import { CenteredScreen } from "./CompanyChat";

export function Landing() {
  const router = useRouter();
  const [value, setValue] = useState("");
  const slug = slugify(value);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (slug) router.push(`/c/${slug}`);
  }

  return (
    <CenteredScreen title="Customer support, one link per company">
      <p>
        Each company has its own support chat at <span className="font-semibold text-ink">/c/&lt;company&gt;</span>. Open
        the link you were given, or enter the company here.
      </p>
      <form onSubmit={handleSubmit} className="mt-7 w-full max-w-sm">
        <div className="flex items-center gap-1.5 rounded-full border-[1.5px] border-line bg-surface py-1.5 pl-5 pr-1.5 transition-colors duration-200 focus-within:border-accent">
          <label htmlFor="company-slug" className="shrink-0 text-[15px] text-muted">
            /c/
          </label>
          <input
            id="company-slug"
            value={value}
            onChange={(event) => setValue(event.target.value)}
            placeholder="acme"
            autoComplete="off"
            spellCheck={false}
            className="min-w-0 flex-1 bg-transparent py-2 text-[15px] text-ink outline-none placeholder:text-muted"
          />
          <button
            type="submit"
            disabled={!slug}
            className="h-10 shrink-0 rounded-full bg-accent px-4 text-[13px] font-semibold text-on-accent transition-all duration-200 hover:scale-105 active:scale-95 disabled:scale-100 disabled:bg-surface-2 disabled:text-muted"
          >
            Open chat
          </button>
        </div>
      </form>
    </CenteredScreen>
  );
}

"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import type { UserRole } from "../../lib/types";
import { LogoMark } from "../Logo";
import { homeFor, useAdminAuth } from "./AdminAuthProvider";

/**
 * Renders `children` only for a signed-in user with `role`. Anyone signed out
 * goes to the login page; a signed-in user with another role goes to their own home.
 */
export function RoleGate({ role, children }: { role: Exclude<UserRole, "customer">; children: ReactNode }) {
  const auth = useAdminAuth();
  const router = useRouter();
  const pathname = usePathname();

  const redirect =
    auth.status === "signed-out"
      ? `/admin/login?next=${encodeURIComponent(pathname)}`
      : auth.status === "signed-in" && auth.user.role !== role
        ? homeFor(auth.user)
        : null;

  useEffect(() => {
    if (redirect) router.replace(redirect);
  }, [redirect, router]);

  if (auth.status === "signed-in" && !redirect) return children;
  return <FullScreenStatus label={auth.status === "checking" ? "Checking your session…" : "Redirecting…"} />;
}

export function FullScreenStatus({ label }: { label: string }) {
  return (
    <div className="flex h-dvh items-center justify-center bg-bg">
      <p role="status" className="flex animate-shimmer flex-col items-center gap-4 text-[15px] text-muted">
        <LogoMark size={44} />
        {label}
      </p>
    </div>
  );
}

"use client";

import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { AdminShell } from "./AdminShell";
import { AnalyticsProvider } from "./AnalyticsProvider";
import { KnowledgeProvider } from "./KnowledgeProvider";
import { RoleGate } from "./RoleGate";

export const ADMIN_LOGIN_PATH = "/admin/login";

/**
 * Everything under /admin. The login page stands alone; every other page is
 * for company admins only, and loads company data only once that is confirmed.
 */
export function AdminArea({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  if (pathname === ADMIN_LOGIN_PATH) return children;

  return (
    <RoleGate role="admin">
      <AnalyticsProvider>
        <KnowledgeProvider>
          <AdminShell>{children}</AdminShell>
        </KnowledgeProvider>
      </AnalyticsProvider>
    </RoleGate>
  );
}

import type { Metadata } from "next";
import type { ReactNode } from "react";
import { AdminShell } from "../../components/admin/AdminShell";
import { AnalyticsProvider } from "../../components/admin/AnalyticsProvider";

export const metadata: Metadata = {
  title: "RAG Admin",
  description: "Usage dashboard and question analytics for the support assistant.",
};

export default function AdminLayout({ children }: { children: ReactNode }) {
  return (
    <AnalyticsProvider>
      <AdminShell>{children}</AdminShell>
    </AnalyticsProvider>
  );
}

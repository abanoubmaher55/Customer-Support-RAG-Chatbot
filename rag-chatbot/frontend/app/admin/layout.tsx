import type { Metadata } from "next";
import type { ReactNode } from "react";
import { AdminShell } from "../../components/admin/AdminShell";
import { AnalyticsProvider } from "../../components/admin/AnalyticsProvider";
import { KnowledgeProvider } from "../../components/admin/KnowledgeProvider";

export const metadata: Metadata = {
  title: "Gradient X · Mission control",
  description: "Usage, question analytics and the knowledge base behind the support assistant.",
};

export default function AdminLayout({ children }: { children: ReactNode }) {
  return (
    <AnalyticsProvider>
      <KnowledgeProvider>
        <AdminShell>{children}</AdminShell>
      </KnowledgeProvider>
    </AnalyticsProvider>
  );
}

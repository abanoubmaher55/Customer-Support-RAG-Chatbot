import type { Metadata } from "next";
import type { ReactNode } from "react";
import { AdminArea } from "../../components/admin/AdminArea";
import { AdminAuthProvider } from "../../components/admin/AdminAuthProvider";

export const metadata: Metadata = {
  title: "Gradient X · Mission control",
  description: "Usage, question analytics and the knowledge base behind the support assistant.",
};

export default function AdminLayout({ children }: { children: ReactNode }) {
  return (
    <AdminAuthProvider>
      <AdminArea>{children}</AdminArea>
    </AdminAuthProvider>
  );
}

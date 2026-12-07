import type { Metadata } from "next";
import type { ReactNode } from "react";
import { AdminAuthProvider } from "../../components/admin/AdminAuthProvider";
import { RoleGate } from "../../components/admin/RoleGate";

export const metadata: Metadata = {
  title: "Gradient X · Platform super admin",
  description: "Companies and their admins.",
};

export default function SuperAdminLayout({ children }: { children: ReactNode }) {
  return (
    <AdminAuthProvider>
      <RoleGate role="super_admin">{children}</RoleGate>
    </AdminAuthProvider>
  );
}

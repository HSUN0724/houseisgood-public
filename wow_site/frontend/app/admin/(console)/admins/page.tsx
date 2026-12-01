import type { Metadata } from "next";

import { AdminAccounts } from "@/components/admin/AdminAccounts";

export const metadata: Metadata = {
  title: "管理員｜WOW 挖屋",
  robots: { index: false, follow: false },
};

export default function AdminAccountsPage() {
  return <AdminAccounts />;
}

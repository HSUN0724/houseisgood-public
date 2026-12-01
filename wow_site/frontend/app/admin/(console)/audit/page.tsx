import type { Metadata } from "next";

import { AuditLog } from "@/components/admin/AuditLog";

export const metadata: Metadata = {
  title: "稽核紀錄｜WOW 挖屋",
  robots: { index: false, follow: false },
};

export default function AuditPage() {
  return <AuditLog />;
}

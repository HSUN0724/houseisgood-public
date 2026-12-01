import type { Metadata } from "next";

import { AdminPromos } from "@/components/admin/AdminPromos";

export const metadata: Metadata = {
  title: "搜尋頁輪播｜WOW 挖屋",
  robots: { index: false, follow: false },
};

export default function AdminPromosPage() {
  return <AdminPromos />;
}

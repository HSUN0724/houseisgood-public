import type { Metadata } from "next";

import { AdminDashboard } from "@/components/admin/AdminDashboard";

export const metadata: Metadata = {
  title: "儀表板｜WOW 挖屋",
  // 後台不該被搜尋引擎索引。
  robots: { index: false, follow: false },
};

/**
 * 儀表板頁。這裡刻意保持為 server component：只有 `metadata` 需要它，
 * 資料與互動都在 `AdminDashboard`（client）裡。
 */
export default function AdminDashboardPage() {
  return <AdminDashboard />;
}

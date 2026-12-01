import type { Metadata } from "next";

import { AdminJobs } from "@/components/admin/AdminJobs";

export const metadata: Metadata = {
  title: "批次任務｜WOW 挖屋",
  robots: { index: false, follow: false },
};

/**
 * 批次任務頁。保持 server component 只是為了 `metadata`；
 * 資料與互動都在 `AdminJobs`（client）。
 */
export default function AdminJobsPage() {
  return <AdminJobs />;
}

"use client";

import { AdminGate } from "@/components/admin/AdminGate";
import { AdminShell } from "@/components/admin/AdminShell";

/**
 * 後台版面：先確認登入（AdminGate），再套上用權限過濾過的側欄。
 * 租客的導覽列與聊天按鈕由根 layout 的 SiteChrome 在 /admin 隱藏。
 */
export default function AdminLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <AdminGate>
      {(admin) => <AdminShell admin={admin}>{children}</AdminShell>}
    </AdminGate>
  );
}

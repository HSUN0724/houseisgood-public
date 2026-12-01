"use client";

import { createContext, useContext } from "react";

import type { AdminUser } from "@/lib/admin-api";

/**
 * 目前登入的管理員。
 *
 * `AdminGate` 已經打過 `/api/admin/auth/me`，子頁面不必再打一次；用 context
 * 傳下去，頁面才能依權限決定要不要顯示操作按鈕（真正的檢查仍在 API）。
 */
const AdminContext = createContext<AdminUser | null>(null);

export function AdminProvider({
  admin,
  children,
}: {
  admin: AdminUser;
  children: React.ReactNode;
}) {
  return <AdminContext.Provider value={admin}>{children}</AdminContext.Provider>;
}

export function useAdmin(): AdminUser {
  const admin = useContext(AdminContext);
  if (!admin) {
    throw new Error("useAdmin 只能用在 AdminGate 底下的頁面");
  }
  return admin;
}

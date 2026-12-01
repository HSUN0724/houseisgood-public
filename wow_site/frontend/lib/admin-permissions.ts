import type { AdminRole, AdminUser, Permission } from "@/lib/admin-api";

export const ROLE_LABELS: Record<AdminRole, string> = {
  super_admin: "超級管理員",
  operator: "營運人員",
  reviewer: "審核人員",
};

/**
 * 前端只知道「這個人能不能看到某個入口」；真正的權限檢查在 API。
 * 因此這裡沒有權限時就只是不顯示，不是安全邊界。
 */
export function hasPermission(
  admin: Pick<AdminUser, "permissions"> | null | undefined,
  permission: Permission
): boolean {
  return Boolean(admin?.permissions.includes(permission));
}

export function roleLabel(role: AdminRole): string {
  return ROLE_LABELS[role] ?? role;
}

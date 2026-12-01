import type { AdminUser, Permission } from "@/lib/admin-api";
import { ADMIN_ROOT } from "@/lib/admin-path";
import { hasPermission } from "@/lib/admin-permissions";

export type AdminNavItem = {
  href: string;
  label: string;
  permission: Permission;
  /**
   * 功能是否已完成。Phase 1 只有儀表板；其餘入口先留在清單裡，
   * 之後完成一個就打開一個，不必再改選單結構。
   */
  enabled: boolean;
};

export const ADMIN_NAV: AdminNavItem[] = [
  { href: "/admin", label: "儀表板", permission: "dashboard:view", enabled: true },
  { href: "/admin/jobs", label: "批次任務", permission: "job:view", enabled: true },
  {
    href: "/admin/landlord",
    label: "房東審核",
    permission: "landlord:view",
    enabled: false,
  },
  {
    href: "/admin/promos",
    label: "搜尋頁輪播",
    permission: "promo:manage",
    enabled: true,
  },
  {
    href: "/admin/admins",
    label: "管理員",
    permission: "admin:manage",
    enabled: true,
  },
  {
    href: "/admin/audit",
    label: "稽核紀錄",
    permission: "audit:view",
    enabled: true,
  },
];

/** 單一選單項目是否該顯示給這位管理員。 */
export function canSeeNavItem(
  item: AdminNavItem,
  admin: Pick<AdminUser, "permissions"> | null | undefined
): boolean {
  return item.enabled && hasPermission(admin, item.permission);
}

/** 側欄實際要顯示的項目。 */
export function visibleNav(
  admin: Pick<AdminUser, "permissions"> | null | undefined
): AdminNavItem[] {
  return ADMIN_NAV.filter((item) => canSeeNavItem(item, admin));
}

/**
 * 側欄的「目前在這一頁」。
 *
 * 儀表板的 href 是 `/admin`，用一般的 `startsWith(href + "/")` 會讓
 * `/admin/jobs` 同時點亮儀表板與批次任務，所以根路徑必須完全相等。
 */
export function isActivePath(href: string, pathname: string): boolean {
  if (!pathname) return false;
  if (href === ADMIN_ROOT) {
    return pathname === ADMIN_ROOT || pathname === `${ADMIN_ROOT}/`;
  }
  return pathname === href || pathname.startsWith(`${href}/`);
}

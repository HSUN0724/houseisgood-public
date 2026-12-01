import { describe, expect, test } from "vitest";

import type { AdminRole, Permission } from "./admin-api";
import { hasPermission, ROLE_LABELS, roleLabel } from "./admin-permissions";
import {
  ADMIN_NAV,
  canSeeNavItem,
  isActivePath,
  visibleNav,
} from "./admin-nav";

// 與後端 ROLE_PERMISSIONS 對齊；後端測試是那張表的來源。
const PERMISSIONS: Record<AdminRole, Permission[]> = {
  super_admin: [
    "dashboard:view",
    "job:view",
    "job:run",
    "landlord:view",
    "landlord:review",
    "landlord:pii",
    "promo:manage",
    "admin:manage",
    "audit:view",
  ],
  operator: ["dashboard:view", "job:view", "job:run", "promo:manage"],
  reviewer: [
    "dashboard:view",
    "job:view",
    "landlord:view",
    "landlord:review",
    "landlord:pii",
  ],
};

function admin(role: AdminRole) {
  return { permissions: PERMISSIONS[role] };
}

describe("hasPermission", () => {
  test("有權限時為 true，沒有時為 false", () => {
    expect(hasPermission(admin("operator"), "job:run")).toBe(true);
    expect(hasPermission(admin("operator"), "landlord:review")).toBe(false);
    expect(hasPermission(admin("reviewer"), "landlord:review")).toBe(true);
    expect(hasPermission(admin("reviewer"), "job:run")).toBe(false);
  });

  test("未登入時一律 false", () => {
    expect(hasPermission(null, "dashboard:view")).toBe(false);
    expect(hasPermission(undefined, "dashboard:view")).toBe(false);
  });
});

describe("角色標籤", () => {
  test("三種角色都有中文名稱", () => {
    expect(roleLabel("super_admin")).toBe("超級管理員");
    expect(roleLabel("operator")).toBe("營運人員");
    expect(roleLabel("reviewer")).toBe("審核人員");
    expect(Object.keys(ROLE_LABELS)).toHaveLength(3);
  });
});

describe("側欄選單", () => {
  test("只顯示已完成且有權限的項目", () => {
    // 三種角色都有儀表板與批次任務；輪播給營運人員；管理員與稽核只有 super_admin 有權限。
    expect(visibleNav(admin("super_admin")).map((item) => item.label)).toEqual([
      "儀表板",
      "批次任務",
      "搜尋頁輪播",
      "管理員",
      "稽核紀錄",
    ]);
    expect(visibleNav(admin("operator")).map((item) => item.label)).toEqual([
      "儀表板",
      "批次任務",
      "搜尋頁輪播",
    ]);
    expect(visibleNav(admin("reviewer")).map((item) => item.label)).toEqual([
      "儀表板",
      "批次任務",
    ]);
  });

  test("未完成的入口不論權限都不顯示", () => {
    const landlord = ADMIN_NAV.find((item) => item.href === "/admin/landlord");
    expect(landlord).toBeDefined();
    // reviewer 有 landlord:view，但房東審核還沒做完。
    expect(canSeeNavItem(landlord!, admin("reviewer"))).toBe(false);
  });

  test("權限不足時即使功能完成也不顯示", () => {
    const audit = ADMIN_NAV.find((item) => item.href === "/admin/audit")!;
    const enabledAudit = { ...audit, enabled: true };
    expect(canSeeNavItem(enabledAudit, admin("super_admin"))).toBe(true);
    expect(canSeeNavItem(enabledAudit, admin("operator"))).toBe(false);
    expect(canSeeNavItem(enabledAudit, admin("reviewer"))).toBe(false);
  });

  test("沒有登入者時側欄是空的", () => {
    expect(visibleNav(null)).toEqual([]);
  });
});

describe("isActivePath", () => {
  test("儀表板只有在 /admin 時才算在這一頁", () => {
    expect(isActivePath("/admin", "/admin")).toBe(true);
    expect(isActivePath("/admin", "/admin/")).toBe(true);
    // 子頁面不該同時點亮儀表板。
    expect(isActivePath("/admin", "/admin/jobs")).toBe(false);
  });

  test("子頁面本身與它的下一層", () => {
    expect(isActivePath("/admin/jobs", "/admin/jobs")).toBe(true);
    expect(isActivePath("/admin/jobs", "/admin/jobs/12")).toBe(true);
    expect(isActivePath("/admin/jobs", "/admin")).toBe(false);
  });

  test("還沒掛載（空字串）時不標示", () => {
    expect(isActivePath("/admin", "")).toBe(false);
  });
});

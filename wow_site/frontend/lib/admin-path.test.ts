import { describe, expect, test } from "vitest";

import {
  ADMIN_LOGIN_PATH,
  ADMIN_ROOT,
  adminRedirect,
  isAdminPath,
  safeNext,
} from "./admin-path";

describe("isAdminPath", () => {
  test("只認 /admin 本身與其子路徑", () => {
    expect(isAdminPath("/admin")).toBe(true);
    expect(isAdminPath("/admin/jobs")).toBe(true);
    expect(isAdminPath("/administer")).toBe(false);
    expect(isAdminPath("/search")).toBe(false);
    expect(isAdminPath("/")).toBe(false);
  });
});

describe("adminRedirect", () => {
  test("非後台路徑不處理", () => {
    expect(adminRedirect("/search", false)).toBeNull();
    expect(adminRedirect("/", true)).toBeNull();
  });

  test("未登入時導到登入頁並記住原路徑", () => {
    expect(adminRedirect("/admin/jobs", false)).toBe(
      `${ADMIN_LOGIN_PATH}?next=${encodeURIComponent("/admin/jobs")}`
    );
  });

  test("已登入可進入後台", () => {
    expect(adminRedirect("/admin/jobs", true)).toBeNull();
    expect(adminRedirect(ADMIN_ROOT, true)).toBeNull();
  });

  test("已登入還去登入頁時導回儀表板", () => {
    expect(adminRedirect(ADMIN_LOGIN_PATH, true)).toBe(ADMIN_ROOT);
    expect(adminRedirect(ADMIN_LOGIN_PATH, false)).toBeNull();
  });
});

describe("safeNext", () => {
  test("接受後台內部路徑", () => {
    expect(safeNext("/admin")).toBe("/admin");
    expect(safeNext("/admin/jobs?page=2")).toBe("/admin/jobs?page=2");
  });

  test("拒絕外部網址與非後台路徑", () => {
    expect(safeNext("//evil.example/admin")).toBe(ADMIN_ROOT);
    expect(safeNext("https://evil.example")).toBe(ADMIN_ROOT);
    expect(safeNext("/search")).toBe(ADMIN_ROOT);
    expect(safeNext("/administrator")).toBe(ADMIN_ROOT);
    expect(safeNext("\\evil")).toBe(ADMIN_ROOT);
    expect(safeNext("/admin/\n/x")).toBe(ADMIN_ROOT);
  });

  test("沒有值時回儀表板", () => {
    expect(safeNext(null)).toBe(ADMIN_ROOT);
    expect(safeNext(undefined)).toBe(ADMIN_ROOT);
    expect(safeNext("")).toBe(ADMIN_ROOT);
  });
});

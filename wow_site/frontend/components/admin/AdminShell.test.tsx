import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, test, vi } from "vitest";

const { pathname } = vi.hoisted(() => ({ pathname: { current: "/admin" } }));

vi.mock("next/navigation", () => ({
  usePathname: () => pathname.current,
}));

vi.mock("@/lib/admin-api", () => ({
  adminLogout: vi.fn(),
}));

import type { AdminUser } from "@/lib/admin-api";
import { AdminShell } from "./AdminShell";

const SUPER_ADMIN: AdminUser = {
  id: 1,
  email: "max@wow.idv.tw",
  display_name: "Max",
  role: "super_admin",
  permissions: [
    "dashboard:view",
    "job:view",
    "job:run",
    "admin:manage",
    "audit:view",
    "landlord:view",
    "landlord:review",
    "landlord:pii",
  ],
};

const REVIEWER: AdminUser = {
  ...SUPER_ADMIN,
  id: 2,
  role: "reviewer",
  permissions: ["dashboard:view", "job:view", "landlord:view"],
};

function renderShell(admin: AdminUser = SUPER_ADMIN) {
  return render(
    <AdminShell admin={admin}>
      <p>頁面內容</p>
    </AdminShell>
  );
}

function currentNav(): string | null {
  const active = screen
    .getAllByRole("link")
    .filter((link) => link.getAttribute("aria-current") === "page");
  return active.length === 1 ? active[0].textContent : `(${active.length} 個)`;
}

describe("後台外框側欄", () => {
  beforeEach(() => {
    // 每個測試從儀表板開始。
    pathname.current = "/admin";
  });

  test("標示目前所在頁面", () => {
    renderShell();

    expect(currentNav()).toBe("儀表板");
  });

  test("換頁後綠色標記跟著換", () => {
    const { rerender } = renderShell();
    expect(currentNav()).toBe("儀表板");

    // 模擬從 /admin 導覽到 /admin/jobs：layout 不會重新掛載，只會換 pathname。
    pathname.current = "/admin/jobs";
    rerender(
      <AdminShell admin={SUPER_ADMIN}>
        <p>頁面內容</p>
      </AdminShell>
    );

    expect(currentNav()).toBe("批次任務");
  });

  test("子路徑也算在同一頁", () => {
    pathname.current = "/admin/jobs/123";
    renderShell();

    expect(currentNav()).toBe("批次任務");
  });

  test("沒有權限的項目不會出現在側欄", () => {
    renderShell(REVIEWER);

    const labels = screen.getAllByRole("link").map((link) => link.textContent);
    expect(labels).toContain("儀表板");
    expect(labels).toContain("批次任務");
    // 管理員／稽核紀錄只有 super_admin 看得到。
    expect(labels).not.toContain("管理員");
    expect(labels).not.toContain("稽核紀錄");
  });

  test("顯示目前登入者與角色", () => {
    renderShell();

    expect(screen.getByText("Max")).toBeTruthy();
    expect(screen.getByText("超級管理員")).toBeTruthy();
  });
});

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test, vi } from "vitest";

vi.mock("@/lib/admin-audit", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/admin-audit")>();
  return { ...actual, fetchAudit: vi.fn() };
});

vi.mock("@/lib/admin-admins", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/admin-admins")>();
  return { ...actual, fetchAdmins: vi.fn() };
});

import { fetchAudit, type AuditPage } from "@/lib/admin-audit";
import { fetchAdmins } from "@/lib/admin-admins";
import AuditPage_ from "./page";

const loadAudit = vi.mocked(fetchAudit);
const loadAdmins = vi.mocked(fetchAdmins);

function page(overrides: Partial<AuditPage> = {}): AuditPage {
  return {
    entries: [
      {
        id: 2,
        action: "admin.job.run",
        admin_id: 1,
        admin_email: "boss@wow.idv.tw",
        target_type: "admin_job",
        target_id: "7",
        detail: { job_key: "demo.sleep" },
        ip: "1.2.3.4",
        created_at: "2026-11-02T02:00:00Z",
      },
      {
        id: 1,
        action: "admin.account.role_change",
        admin_id: null,
        admin_email: null,
        target_type: "admin_user",
        target_id: "2",
        detail: {},
        ip: null,
        created_at: "2026-11-01T02:00:00Z",
      },
    ],
    total: 2,
    page: 1,
    per_page: 50,
    pages: 1,
    ...overrides,
  };
}

describe("稽核紀錄頁", () => {
  beforeEach(() => {
    loadAudit.mockReset();
    loadAdmins.mockReset();
    loadAudit.mockResolvedValue(page());
    loadAdmins.mockResolvedValue([
      {
        id: 1,
        email: "boss@wow.idv.tw",
        display_name: "老板",
        role: "super_admin",
        status: "A",
        must_change_password: false,
        password_expires_at: null,
        last_login_at: null,
        created_at: "2026-11-01T00:00:00Z",
      },
    ]);
  });

  test("列出紀錄並在第一次載入時排除登入成功", async () => {
    render(<AuditPage_ />);

    expect(await screen.findByText("執行任務")).toBeTruthy();
    expect(loadAudit).toHaveBeenCalledWith(
      expect.objectContaining({ include_login_success: false, page: 1 })
    );
  });

  test("系統操作顯示「系統／CLI」", async () => {
    render(<AuditPage_ />);

    expect(await screen.findByText("系統／CLI")).toBeTruthy();
  });

  test("展開詳細可以看到 detail", async () => {
    render(<AuditPage_ />);
    await screen.findByText("執行任務");

    const user = userEvent.setup();
    await user.click(screen.getAllByRole("button", { name: "詳細" })[0]);

    expect(await screen.findByText(/demo\.sleep/)).toBeTruthy();
  });

  test("套用篩選會帶入參數並回到第 1 頁", async () => {
    render(<AuditPage_ />);
    await screen.findByText("執行任務");

    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText("動作"), "admin.job.run");
    await user.click(screen.getByRole("button", { name: "套用" }));

    await waitFor(() =>
      expect(loadAudit).toHaveBeenLastCalledWith(
        expect.objectContaining({ action: "admin.job.run", page: 1 })
      )
    );
  });

  test("分頁可以往下翻", async () => {
    loadAudit.mockResolvedValue(page({ page: 1, pages: 3, total: 120 }));
    render(<AuditPage_ />);
    await screen.findByText("執行任務");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "下一頁" }));

    await waitFor(() =>
      expect(loadAudit).toHaveBeenLastCalledWith(
        expect.objectContaining({ page: 2 })
      )
    );
  });

  test("沒有資料時顯示提示", async () => {
    loadAudit.mockResolvedValue(page({ entries: [], total: 0 }));

    render(<AuditPage_ />);

    expect(await screen.findByText("沒有符合條件的紀錄")).toBeTruthy();
  });
});

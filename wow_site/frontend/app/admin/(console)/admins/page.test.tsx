import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test, vi } from "vitest";

vi.mock("@/lib/admin-admins", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/admin-admins")>();
  return {
    ...actual,
    fetchAdmins: vi.fn(),
    createAdmin: vi.fn(),
    updateAdmin: vi.fn(),
    resetAdminPassword: vi.fn(),
    forcePasswordChange: vi.fn(),
  };
});

import {
  createAdmin,
  fetchAdmins,
  forcePasswordChange,
  resetAdminPassword,
  updateAdmin,
  type AdminAccount,
} from "@/lib/admin-admins";
import AdminAccountsPage from "./page";

const loadAdmins = vi.mocked(fetchAdmins);
const create = vi.mocked(createAdmin);
const update = vi.mocked(updateAdmin);
const reset = vi.mocked(resetAdminPassword);
const force = vi.mocked(forcePasswordChange);

function account(overrides: Partial<AdminAccount> = {}): AdminAccount {
  return {
    id: 1,
    email: "boss@wow.idv.tw",
    display_name: "老板",
    role: "super_admin",
    status: "A",
    must_change_password: false,
    password_expires_at: "2027-01-01T00:00:00Z",
    last_login_at: null,
    created_at: "2026-11-01T00:00:00Z",
    ...overrides,
  };
}

describe("管理員管理頁", () => {
  beforeEach(() => {
    loadAdmins.mockReset();
    create.mockReset();
    update.mockReset();
    reset.mockReset();
    force.mockReset();
    loadAdmins.mockResolvedValue([account()]);
  });

  test("列出帳號與待變更提示", async () => {
    loadAdmins.mockResolvedValue([
      account(),
      account({ id: 2, email: "new@wow.idv.tw", must_change_password: true }),
    ]);

    render(<AdminAccountsPage />);

    expect(await screen.findByText("new@wow.idv.tw")).toBeTruthy();
    expect(screen.getByText("待變更密碼")).toBeTruthy();
  });

  test("新增管理員後顯示一次性密碼", async () => {
    create.mockResolvedValue({
      admin: account({ id: 3, email: "new@wow.idv.tw" }),
      initial_password: "Abcdefghijkmnpqrstu",
    });

    render(<AdminAccountsPage />);
    await screen.findByText("boss@wow.idv.tw");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "新增管理員" }));
    await user.type(screen.getByLabelText("Email"), "new@wow.idv.tw");
    await user.type(screen.getByLabelText("名稱"), "新人");
    await user.click(screen.getByRole("button", { name: "建立並產生密碼" }));

    await waitFor(() => expect(create).toHaveBeenCalled());
    expect((create.mock.calls[0][0] as { role: string }).role).toBe("operator");
    expect(await screen.findByText("Abcdefghijkmnpqrstu")).toBeTruthy();
  });

  test("改角色會呼叫 API", async () => {
    update.mockResolvedValue(account({ id: 2, role: "reviewer" }));
    loadAdmins.mockResolvedValue([
      account(),
      account({ id: 2, email: "op@wow.idv.tw", role: "operator" }),
    ]);

    render(<AdminAccountsPage />);
    await screen.findByText("op@wow.idv.tw");

    const user = userEvent.setup();
    await user.selectOptions(
      screen.getByLabelText("op@wow.idv.tw 的角色"),
      "reviewer"
    );

    await waitFor(() =>
      expect(update).toHaveBeenCalledWith(2, { role: "reviewer" })
    );
  });

  test("停用最後一位超級管理員會顯示錯誤", async () => {
    update.mockRejectedValue(
      new Error("不可降級或停用最後一位啟用中的超級管理員")
    );

    render(<AdminAccountsPage />);
    await screen.findByText("boss@wow.idv.tw");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "停用" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("最後一位");
  });

  test("重設密碼會顯示新的一次性密碼", async () => {
    loadAdmins.mockResolvedValue([
      account(),
      account({ id: 2, email: "op@wow.idv.tw", role: "operator" }),
    ]);
    reset.mockResolvedValue({
      admin: account({ id: 2, email: "op@wow.idv.tw", must_change_password: true }),
      initial_password: "Zyxwvutsrqponmlkjihg",
    });

    render(<AdminAccountsPage />);
    await screen.findByText("op@wow.idv.tw");

    const user = userEvent.setup();
    await user.click(screen.getAllByRole("button", { name: "重設密碼" })[1]);

    expect(await screen.findByText("Zyxwvutsrqponmlkjihg")).toBeTruthy();
  });

  test("強制變更會呼叫 API", async () => {
    force.mockResolvedValue(account());

    render(<AdminAccountsPage />);
    await screen.findByText("boss@wow.idv.tw");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "強制變更" }));

    await waitFor(() => expect(force).toHaveBeenCalledWith(1));
  });
});

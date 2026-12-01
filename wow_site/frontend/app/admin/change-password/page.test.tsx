import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test, vi } from "vitest";

const replace = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
}));

vi.mock("@/lib/admin-api", () => ({
  fetchAdmin: vi.fn(),
  changePassword: vi.fn(),
  mustChangePassword: (admin: {
    must_change_password?: boolean;
    password_expired?: boolean;
  }) => Boolean(admin?.must_change_password || admin?.password_expired),
}));

import { changePassword, fetchAdmin } from "@/lib/admin-api";
import ChangePasswordPage from "./page";

const loadAdmin = vi.mocked(fetchAdmin);
const submitChange = vi.mocked(changePassword);

const ADMIN = {
  id: 1,
  email: "ops@wow.idv.tw",
  display_name: "營運",
  role: "operator" as const,
  permissions: [],
  must_change_password: true,
};

async function fill(current: string, next: string, confirm = next) {
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText("目前的密碼"), current);
  await user.type(screen.getByLabelText("新密碼"), next);
  await user.type(screen.getByLabelText("再輸入一次"), confirm);
  await user.click(screen.getByRole("button", { name: "設定新密碼" }));
}

describe("強制改密碼頁", () => {
  beforeEach(() => {
    replace.mockReset();
    loadAdmin.mockReset();
    submitChange.mockReset();
    loadAdmin.mockResolvedValue(ADMIN);
  });

  test("顯示帳號與表單", async () => {
    render(<ChangePasswordPage />);

    expect(await screen.findByText(/ops@wow\.idv\.tw/)).toBeTruthy();
    expect(screen.getByLabelText("目前的密碼")).toBeTruthy();
  });

  test("兩次新密碼不同時不送出", async () => {
    render(<ChangePasswordPage />);

    await fill("one-time-password", "brand-new-password", "different-password");

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("不一致");
    expect(submitChange).not.toHaveBeenCalled();
  });

  test("新密碼太短時不送出", async () => {
    render(<ChangePasswordPage />);

    await fill("one-time-password", "short");

    expect((await screen.findByRole("alert")).textContent).toContain("12");
    expect(submitChange).not.toHaveBeenCalled();
  });

  test("成功後回到儀表板", async () => {
    submitChange.mockResolvedValue(undefined);
    render(<ChangePasswordPage />);

    await fill("one-time-password", "brand-new-password");

    await waitFor(() =>
      expect(submitChange).toHaveBeenCalledWith(
        "one-time-password",
        "brand-new-password"
      )
    );
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/admin"));
  });

  test("失敗時顯示後端訊息", async () => {
    submitChange.mockRejectedValue(new Error("目前的密碼不正確"));
    render(<ChangePasswordPage />);

    await fill("wrong", "brand-new-password");

    expect((await screen.findByRole("alert")).textContent).toContain(
      "目前的密碼不正確"
    );
  });

  test("不需要改密碼的人會被導回儀表板", async () => {
    loadAdmin.mockResolvedValue({ ...ADMIN, must_change_password: false });

    render(<ChangePasswordPage />);

    await waitFor(() => expect(replace).toHaveBeenCalledWith("/admin"));
  });
});

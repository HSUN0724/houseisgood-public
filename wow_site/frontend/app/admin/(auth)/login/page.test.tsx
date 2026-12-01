import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test, vi } from "vitest";

const replace = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
}));

vi.mock("@/lib/admin-api", () => ({
  adminLogin: vi.fn(),
  mustChangePassword: (admin: {
    must_change_password?: boolean;
    password_expired?: boolean;
  }) => Boolean(admin?.must_change_password || admin?.password_expired),
}));

import { adminLogin } from "@/lib/admin-api";
import AdminLoginPage from "./page";

const login = vi.mocked(adminLogin);

const LOGIN_RESULT = {
  id: 1,
  email: "ops@wow.idv.tw",
  display_name: "營運",
  role: "operator" as const,
  permissions: ["dashboard:view" as const],
};

/** 模擬使用者開啟的網址（含 ?next=）。 */
function visit(query: string) {
  window.history.replaceState({}, "", `/admin/login${query}`);
}

async function fillAndSubmit() {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Email"), "ops@wow.idv.tw");
  await user.type(screen.getByLabelText("密碼"), "a-very-long-password");
  await user.click(screen.getByRole("button", { name: "登入" }));
}

describe("管理後台登入頁", () => {
  beforeEach(() => {
    replace.mockReset();
    login.mockReset();
    visit("?next=/admin/jobs");
  });

  test("登入成功後前往 next 指定的頁面", async () => {
    login.mockResolvedValue(LOGIN_RESULT);

    render(<AdminLoginPage />);

    expect(screen.getByText("管理後台登入")).toBeTruthy();
    await fillAndSubmit();

    await waitFor(() => expect(replace).toHaveBeenCalledWith("/admin/jobs"));
    expect(login).toHaveBeenCalledWith(
      "ops@wow.idv.tw",
      "a-very-long-password"
    );
  });

  test("登入失敗時顯示錯誤且不轉導", async () => {
    login.mockRejectedValue(new Error("電子郵件或密碼不正確"));

    render(<AdminLoginPage />);
    await fillAndSubmit();

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("電子郵件或密碼不正確");
    expect(replace).not.toHaveBeenCalled();
  });

  test("next 指向外部網址時回到 /admin", async () => {
    // safeNext 會把外部網址換成後台首頁，避免 open redirect。
    visit("?next=//evil.example");
    login.mockResolvedValue(LOGIN_RESULT);

    render(<AdminLoginPage />);
    await fillAndSubmit();

    await waitFor(() => expect(replace).toHaveBeenCalledWith("/admin"));
  });

  test("帶 expired=1 時顯示登入已失效", () => {
    visit("?expired=1");

    render(<AdminLoginPage />);

    expect(screen.getByRole("status").textContent).toContain("登入已失效");
  });

  test("需要改密碼時導到改密碼頁", async () => {
    visit("?next=/admin/jobs");
    login.mockResolvedValue({ ...LOGIN_RESULT, must_change_password: true });

    render(<AdminLoginPage />);
    await fillAndSubmit();

    await waitFor(() =>
      expect(replace).toHaveBeenCalledWith("/admin/change-password")
    );
  });

  test("沒有 next 時回到 /admin", async () => {
    visit("");
    login.mockResolvedValue(LOGIN_RESULT);

    render(<AdminLoginPage />);
    await fillAndSubmit();

    await waitFor(() => expect(replace).toHaveBeenCalledWith("/admin"));
  });
});

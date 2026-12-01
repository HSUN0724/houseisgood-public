import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import ResetPasswordPage from "@/app/reset-password/page";
import { api } from "@/lib/api";

const navigation = vi.hoisted(() => ({ query: "" }));
vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(navigation.query),
}));
vi.mock("@/lib/api", () => ({ api: vi.fn() }));

beforeEach(() => {
  vi.clearAllMocks();
  // jsdom 不播放影片；此處只驗證重設 API，影片互動由登入測試覆蓋。
  vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  navigation.query = "";
});

afterEach(() => { vi.restoreAllMocks(); });

test("從信件網址取得 token，畫面只提供密碼輸入", async () => {
  navigation.query = "token=test-reset-token";
  vi.mocked(api).mockResolvedValue({ message: "密碼更新成功" });
  const user = userEvent.setup();
  const { container } = render(<ResetPasswordPage />);

  // 使用者不需要閱讀、複製或編輯 token，但提交仍需帶上它。
  expect(screen.queryByText(/重設連結 token/)).toBeNull();
  expect(container.querySelector('input[id="token"]')).toBeNull();
  expect(screen.queryByDisplayValue("test-reset-token")).toBeNull();
  await user.type(screen.getByLabelText("新密碼"), "New12345");
  await user.type(screen.getByLabelText("確認新密碼"), "New12345");
  await user.click(screen.getByRole("button", { name: "更新密碼" }));

  expect(api).toHaveBeenCalledWith("/api/reset-password", {
    method: "POST",
    body: JSON.stringify({
      token: "test-reset-token",
      new_password: "New12345",
      confirm_password: "New12345",
    }),
  });
  expect(await screen.findByText("密碼更新成功")).toBeTruthy();
});

test("缺少 token 時引導重新申請，不能提交", () => {
  render(<ResetPasswordPage />);
  expect(screen.getByRole("alert").textContent).toContain("重設連結無效");
  expect(screen.getByRole("link", { name: "重新申請" }).getAttribute("href"))
    .toBe("/forgot-password");
  expect((screen.getByRole("button", { name: "更新密碼" }) as HTMLButtonElement)
    .disabled).toBe(true);
  expect(api).not.toHaveBeenCalled();
});

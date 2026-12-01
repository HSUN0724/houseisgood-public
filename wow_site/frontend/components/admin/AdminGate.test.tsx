import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

vi.mock("next/navigation", () => ({ usePathname: () => "/admin" }));

vi.mock("@/lib/admin-api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/admin-api")>();
  return { ...actual, fetchAdmin: vi.fn(), adminLogout: vi.fn() };
});

import { adminLogout, fetchAdmin } from "@/lib/admin-api";
import { ApiError, NETWORK_ERROR } from "@/lib/api";
import { AdminGate } from "./AdminGate";

const loadAdmin = vi.mocked(fetchAdmin);
const logout = vi.mocked(adminLogout);

const ADMIN = {
  id: 1,
  email: "ops@wow.idv.tw",
  display_name: "營運",
  role: "operator" as const,
  permissions: ["dashboard:view" as const],
};

const assign = vi.fn();
const originalLocation = window.location;

beforeEach(() => {
  assign.mockReset();
  loadAdmin.mockReset();
  logout.mockReset();
  logout.mockResolvedValue(undefined);

  Object.defineProperty(window, "location", {
    configurable: true,
    value: { assign, pathname: "/admin", search: "", href: "http://localhost/admin" },
  });
});

afterEach(() => {
  Object.defineProperty(window, "location", {
    configurable: true,
    value: originalLocation,
  });
});

function renderGate() {
  return render(
    <AdminGate>{(admin) => <p>歡迎 {admin.display_name}</p>}</AdminGate>
  );
}

describe("AdminGate", () => {
  test("登入有效時顯示內容", async () => {
    loadAdmin.mockResolvedValue(ADMIN);

    renderGate();

    expect(await screen.findByText("歡迎 營運")).toBeTruthy();
    expect(assign).not.toHaveBeenCalled();
  });

  test("需要改密碼時導到改密碼頁", async () => {
    loadAdmin.mockResolvedValue({ ...ADMIN, must_change_password: true });

    renderGate();

    await waitFor(() =>
      expect(assign).toHaveBeenCalledWith("/admin/change-password")
    );
  });

  test("401 時先清 cookie 再導到登入頁（避免無限迴圈）", async () => {
    loadAdmin.mockRejectedValue(new ApiError("登入已失效，請重新登入", 401));

    renderGate();

    await waitFor(() => expect(logout).toHaveBeenCalledTimes(1));
    expect(assign).toHaveBeenCalledWith(
      "/admin/login?next=%2Fadmin&expired=1"
    );
  });

  test("登出失敗也不影響導頁", async () => {
    loadAdmin.mockRejectedValue(new ApiError("登入已失效", 401));
    logout.mockRejectedValue(new Error("連不上"));

    renderGate();

    await waitFor(() => expect(assign).toHaveBeenCalled());
    expect(assign.mock.calls[0][0]).toContain("/admin/login");
  });

  test("後端連不上時留在畫面上並可重試", async () => {
    loadAdmin.mockRejectedValue(new Error(NETWORK_ERROR));

    renderGate();

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(NETWORK_ERROR);
    // 不要導頁：導頁只會在 proxy 之間來回彈。
    expect(assign).not.toHaveBeenCalled();
    expect(logout).not.toHaveBeenCalled();

    loadAdmin.mockResolvedValue(ADMIN);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "重試" }));

    expect(await screen.findByText("歡迎 營運")).toBeTruthy();
    expect(loadAdmin).toHaveBeenCalledTimes(2);
  });
});

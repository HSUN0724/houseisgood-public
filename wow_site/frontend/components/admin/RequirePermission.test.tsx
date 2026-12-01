import { render, screen } from "@testing-library/react";
import { describe, expect, test } from "vitest";

import type { AdminUser } from "@/lib/admin-api";
import { RequirePermission } from "./RequirePermission";

const reviewer: AdminUser = {
  id: 2,
  email: "review@wow.idv.tw",
  display_name: "審核",
  role: "reviewer",
  permissions: [
    "dashboard:view",
    "job:view",
    "landlord:view",
    "landlord:review",
    "landlord:pii",
  ],
};

describe("RequirePermission", () => {
  test("有權限時顯示內容", () => {
    render(
      <RequirePermission admin={reviewer} permission="landlord:review">
        <p>審核表單</p>
      </RequirePermission>
    );

    expect(screen.getByText("審核表單")).toBeTruthy();
  });

  test("沒有權限時顯示說明而不是內容", () => {
    render(
      <RequirePermission admin={reviewer} permission="job:run">
        <p>執行批次</p>
      </RequirePermission>
    );

    expect(screen.queryByText("執行批次")).toBeNull();
    expect(screen.getByText("沒有權限")).toBeTruthy();
  });
});

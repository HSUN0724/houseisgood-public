import { describe, expect, test } from "vitest";

import {
  ACCOUNT_STATUS_LABEL,
  lastLoginLabel,
  passwordHint,
  type AdminAccount,
} from "./admin-admins";

function account(overrides: Partial<AdminAccount> = {}): AdminAccount {
  return {
    id: 1,
    email: "ops@wow.idv.tw",
    display_name: "營運",
    role: "operator",
    status: "A",
    must_change_password: false,
    password_expires_at: "2027-01-01T00:00:00Z",
    last_login_at: null,
    created_at: "2026-11-01T00:00:00Z",
    ...overrides,
  };
}

const NOW = new Date("2026-11-02T00:00:00Z");

describe("passwordHint", () => {
  test("待變更密碼", () => {
    expect(passwordHint(account({ must_change_password: true }), NOW)).toBe(
      "待變更密碼"
    );
  });

  test("已過期", () => {
    expect(
      passwordHint(account({ password_expires_at: "2026-10-01T00:00:00Z" }), NOW)
    ).toBe("密碼已過期");
  });

  test("快到期時提醒天數", () => {
    const text = passwordHint(
      account({ password_expires_at: "2026-11-09T00:00:00Z" }),
      NOW
    );
    expect(text).toBe("7 天後過期");
  });

  test("還很久就不顯示", () => {
    expect(
      passwordHint(account({ password_expires_at: "2027-01-01T00:00:00Z" }), NOW)
    ).toBeNull();
    expect(passwordHint(account({ password_expires_at: null }), NOW)).toBeNull();
  });
});

describe("lastLoginLabel", () => {
  test("從未登入", () => {
    expect(lastLoginLabel(null)).toBe("從未");
  });

  test("有登入時間", () => {
    const local = new Date(2026, 10, 2, 9, 5);
    expect(lastLoginLabel(local.toISOString())).toBe("2026/11/02 09:05");
  });
});

describe("狀態標籤", () => {
  test("三種狀態都有中文", () => {
    expect(Object.keys(ACCOUNT_STATUS_LABEL)).toEqual(["A", "I", "L"]);
  });
});

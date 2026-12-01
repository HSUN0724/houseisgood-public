import { describe, expect, test } from "vitest";

import { actionLabel, detailText, formatAuditTime } from "./admin-audit";

describe("actionLabel", () => {
  test("已知動作轉中文", () => {
    expect(actionLabel("admin.job.run")).toBe("執行任務");
  });

  test("未知動作照原樣顯示", () => {
    expect(actionLabel("admin.future.thing")).toBe("admin.future.thing");
  });
});

describe("formatAuditTime", () => {
  test("精確到秒", () => {
    const local = new Date(2026, 10, 2, 8, 5, 7);
    expect(formatAuditTime(local.toISOString())).toBe("2026/11/02 08:05:07");
  });

  test("無效值", () => {
    expect(formatAuditTime("not-a-date")).toBe("—");
  });
});

describe("detailText", () => {
  test("空物件顯示破折號", () => {
    expect(detailText({})).toBe("—");
  });

  test("有內容時輸出 JSON", () => {
    expect(detailText({ from: "operator", to: "reviewer" })).toContain(
      '"from": "operator"'
    );
  });
});

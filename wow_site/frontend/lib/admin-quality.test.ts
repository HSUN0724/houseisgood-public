import { describe, expect, test } from "vitest";

import { listingLink, qualityLabel, QUALITY_LABEL } from "./admin-quality";

describe("qualityLabel", () => {
  test("已知項目轉中文", () => {
    expect(qualityLabel("no_renovation")).toBe("無裝潢推估");
  });

  test("未知項目照原樣顯示", () => {
    expect(qualityLabel("no_future_thing")).toBe("no_future_thing");
  });

  test("五個項目都有標籤", () => {
    expect(Object.keys(QUALITY_LABEL)).toHaveLength(5);
  });
});

describe("listingLink", () => {
  test("http 與 https 才給連結", () => {
    expect(listingLink({ source_url: "https://www.591.com.tw/x" })).toBe(
      "https://www.591.com.tw/x"
    );
    expect(listingLink({ source_url: "https://x" })).toContain("https://");
  });

  test("javascript: 或空值不給連結", () => {
    expect(listingLink({ source_url: "javascript:alert(1)" })).toBeNull();
    expect(listingLink({ source_url: null })).toBeNull();
    expect(listingLink({ source_url: "   " })).toBeNull();
  });
});

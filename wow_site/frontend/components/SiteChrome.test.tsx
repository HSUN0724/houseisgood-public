import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, test, vi } from "vitest";

const pathname = vi.hoisted(() => ({ current: "/search" }));

vi.mock("next/navigation", () => ({
  usePathname: () => pathname.current,
}));

import { SiteChrome } from "./SiteChrome";

function renderChrome() {
  return render(
    <SiteChrome
      header={<header>租客導覽</header>}
      footer={<footer>網站頁尾</footer>}
      chat={<div>聊天按鈕</div>}
    >
      <p>頁面內容</p>
    </SiteChrome>
  );
}

describe("SiteChrome", () => {
  beforeEach(() => {
    pathname.current = "/search";
  });

  test("一般頁面顯示導覽、頁尾與聊天按鈕", () => {
    renderChrome();

    expect(screen.getByText("租客導覽")).toBeTruthy();
    expect(screen.getByText("網站頁尾")).toBeTruthy();
    expect(screen.getByText("聊天按鈕")).toBeTruthy();
    expect(screen.getByText("頁面內容")).toBeTruthy();
  });

  test("後台頁面不載入租客的介面", () => {
    pathname.current = "/admin/jobs";
    renderChrome();

    expect(screen.queryByText("租客導覽")).toBeNull();
    expect(screen.queryByText("網站頁尾")).toBeNull();
    expect(screen.queryByText("聊天按鈕")).toBeNull();
    // 內容仍然要渲染，且放在 main 裡。
    expect(screen.getByText("頁面內容")).toBeTruthy();
    expect(screen.getByRole("main")).toBeTruthy();
  });

  test("路徑還沒確定（null）時當成一般頁面", () => {
    pathname.current = "";
    renderChrome();
    expect(screen.getByText("租客導覽")).toBeTruthy();
  });
});

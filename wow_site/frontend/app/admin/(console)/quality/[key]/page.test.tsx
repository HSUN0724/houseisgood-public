import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test, vi } from "vitest";

vi.mock("@/lib/admin-quality", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/admin-quality")>();
  return { ...actual, fetchQualityList: vi.fn() };
});

import { fetchQualityList, type QualityList as QualityListData } from "@/lib/admin-quality";
import { QualityList } from "@/components/admin/QualityList";

const loadQuality = vi.mocked(fetchQualityList);

function data(overrides: Partial<QualityListData> = {}): QualityListData {
  return {
    key: "no_coord",
    label: "無座標",
    total: 32,
    page: 1,
    per_page: 50,
    pages: 1,
    items: [
      {
        id: 11071,
        title: "南港小套房",
        rent: 10500,
        address: "台北市南港區民權街二段",
        district: "南港區",
        source_url: "https://www.591.com.tw/1",
      },
    ],
    ...overrides,
  };
}

// 直接測 client 元件；page.tsx 只是把 `params`（Next 16 是 Promise）解開後傳進來。
function renderPage(key = "no_coord") {
  return render(<QualityList listKey={key} />);
}

describe("資料品質清單頁", () => {
  beforeEach(() => {
    loadQuality.mockReset();
    loadQuality.mockResolvedValue(data());
  });

  test("顯示筆數與房源", async () => {
    renderPage();

    expect(await screen.findByText("無座標")).toBeTruthy();
    expect(screen.getByText(/上架中 32 筆符合/)).toBeTruthy();
    expect(screen.getByText("南港小套房")).toBeTruthy();
    expect(screen.getByRole("link", { name: "591" }).getAttribute("href")).toBe(
      "https://www.591.com.tw/1"
    );
  });

  test("分頁會帶入下一頁", async () => {
    loadQuality.mockResolvedValue(data({ page: 1, pages: 3 }));
    renderPage();
    await screen.findByText("南港小套房");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "下一頁" }));

    await waitFor(() => expect(loadQuality).toHaveBeenLastCalledWith("no_coord", 2));
  });

  test("載入失敗時顯示錯誤與重試", async () => {
    loadQuality.mockRejectedValueOnce(new Error("不認得的品質項目"));
    loadQuality.mockResolvedValueOnce(data());

    renderPage();

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("不認得的品質項目");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "重試" }));

    expect(await screen.findByText("南港小套房")).toBeTruthy();
  });
});

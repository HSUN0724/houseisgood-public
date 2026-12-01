import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import LandingPage from "@/app/page";
import { api } from "@/lib/api";

const mocks = vi.hoisted(() => ({ push: vi.fn(), loadMeta: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: mocks.push }) }));
vi.mock("@/lib/api", () => ({ api: vi.fn() }));
vi.mock("@/components/SearchProvider", () => ({ useSearch: () => ({
  meta: { districts: ["大安區", "中山區", "信義區"] }, loadMeta: mocks.loadMeta,
}) }));
vi.mock("@/components/HomeListingRail", () => ({ HomeListingRail: () => <div>推薦清單</div> }));

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(api).mockResolvedValue({ items: [{ id: 1 }] });
});

test("首頁推薦使用中階裝潢條件，查看更多維持相同條件", async () => {
  render(<LandingPage />);
  await waitFor(() => expect(api).toHaveBeenCalledWith("/api/search", {
    method: "POST", body: JSON.stringify({ page: 1, page_size: 8, renovation_tiers: ["standard"] }),
  }));
  expect(screen.getByRole("link", { name: "查看更多房源 →" }).getAttribute("href"))
    .toBe("/search?renovation=standard");
});

test("從自訂選單選行政區後能送出正確的找房條件", async () => {
  const user = userEvent.setup();
  render(<LandingPage />);
  await user.click(screen.getByRole("combobox", { name: "想住哪裡" }));
  await user.click(screen.getByRole("option", { name: "台北市" }));
  await user.click(screen.getByRole("option", { name: "信義區" }));
  await user.click(screen.getByRole("button", { name: "開始找房" }));
  expect(mocks.push).toHaveBeenCalledWith("/search?districts=%E4%BF%A1%E7%BE%A9%E5%8D%80");
});

test("推薦載入失敗時保留區塊，重試後顯示真實回應清單", async () => {
  vi.mocked(api).mockRejectedValueOnce(new Error("連線失敗"))
    .mockResolvedValueOnce({ items: [{ id: 9 }] });
  const user = userEvent.setup();
  render(<LandingPage />);
  expect(await screen.findByText("推薦房源暫時無法載入，請確認連線後再試一次。")).toBeTruthy();
  await user.click(screen.getByRole("button", { name: "重新載入推薦" }));
  expect(await screen.findByText("推薦清單")).toBeTruthy();
  expect(api).toHaveBeenCalledTimes(2);
});

import { render, screen, cleanup, waitFor, fireEvent } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { compareData, compareItem } from "./__fixtures__/system-compare";
import { rankSystem, loadCompareCriteria, saveCompareCriteria } from "@/lib/personal-compare";
import { initialForm, toCriteria } from "@/lib/search-form";
import ComparePage from "@/app/compare/page";
const { apiMock, compareIds } = vi.hoisted(() => ({ apiMock: vi.fn(), compareIds: { current: [2, 1, 3] } }));
vi.mock("@/lib/api", () => ({ api: apiMock }));
vi.mock("@/lib/use-logged-in", () => ({ useLoggedIn: () => true }));
vi.mock("@/components/MemberPage", () => ({ MemberPage: ({children}: {children: React.ReactNode}) => <main>{children}</main> }));
vi.mock("@/components/CompareTable", () => ({ CompareTable: ({items, onOpenDetail}: {items: {id:number}[]; onOpenDetail?: (item: {id:number}) => void}) => (
  <div>
    <div data-testid="comparison-order">{items.map(item=>item.id).join(",")}</div>
    {items.map(item => <button key={item.id} onClick={() => onOpenDetail?.(item)}>{`查看 ${item.id} 的詳情`}</button>)}
  </div>
) }));
vi.mock("@/components/ListingDetailDialog", () => ({ ListingDetailDialog: ({id, onClose}: {id: number | null; onClose: () => void}) =>
  id === null ? null : <div role="dialog" aria-label="房屋詳細資料">{`詳情 ${id}`}<button onClick={onClose}>關閉</button></div> }));
vi.mock("@/lib/compare", () => ({ getCompareIds: () => compareIds.current, removeCompareId: vi.fn(), setCompareIds: vi.fn() }));
afterEach(() => { cleanup(); localStorage.clear(); vi.clearAllMocks(); compareIds.current = [2, 1, 3]; });
test("necessary conditions precede fixed scores with stable ID tie-break", () => {
  const a=compareItem(3,80), b=compareItem(1,80), c=compareItem(2,null);
  a.hard.status="fail"; b.scores.rent_burden=100;
  expect(rankSystem([a,c,b], ["space", "equipment"]).map(({item})=>item.id)).toEqual([1,2,3]);
  expect(rankSystem([b,a,c], ["space", "equipment"]).map(({item})=>item.id)).toEqual([1,2,3]);
});
test("comparison page shows only the full comparison table", async () => {
  saveCompareCriteria(toCriteria({...initialForm, districts:["大安區"], bathrooms:"1"}, 1));
  const saved=loadCompareCriteria();
  apiMock.mockImplementation(async (path:string, init?:RequestInit) => path === "/api/meta" ? {} : {...compareData,applied_criteria:JSON.parse(String(init?.body)).criteria});
  render(<ComparePage />);
  await waitFor(()=>expect(apiMock).toHaveBeenCalledWith("/api/compare/personal", {
    method:"POST",body:JSON.stringify({listing_ids:[2,1,3],criteria:saved}),
  }));
  expect(screen.getByTestId("comparison-order").textContent).toBe("1,2,3");
  expect(screen.getByText("完整比較表")).toBeTruthy();
  expect(screen.queryByText("取自上次搜尋")).toBeNull();
  expect(screen.queryByText("依系統評分排名")).toBeNull();
  expect(screen.queryByText("目前最適配")).toBeNull();
});
test("all four fixed weights contribute equally when available", () => {
  const a = compareItem(1, 90), b = compareItem(2, 60);
  a.scores = {traffic: 0, equipment: 90, space: 90, rent_burden: 0};
  b.scores = {traffic: 100, equipment: 60, space: 60, rent_burden: 100};
  const ranked = rankSystem([a,b], ["traffic","equipment","space","rent_burden"]);
  expect(ranked.map(entry=>[entry.item.id,entry.fit])).toEqual([[2,80],[1,45]]);
});
test("查看詳情 opens a popup instead of leaving the comparison page", async () => {
  apiMock.mockImplementation(async (path:string) => path === "/api/meta" ? {} : compareData);
  render(<ComparePage />);
  await screen.findByTestId("comparison-order");

  fireEvent.click(screen.getByRole("button", { name: "查看 2 的詳情" }));
  expect(screen.getByRole("dialog", { name: "房屋詳細資料" }).textContent).toContain("詳情 2");
  // 比較表還在後面。
  expect(screen.getByText("完整比較表")).toBeTruthy();

  const calls = apiMock.mock.calls.length;
  fireEvent.click(screen.getByRole("button", { name: "關閉" }));
  expect(screen.queryByRole("dialog")).toBeNull();
  // 清單沒變就不重新載入。
  expect(apiMock.mock.calls.length).toBe(calls);
});
test("closing the popup reloads when the compare list changed inside it", async () => {
  apiMock.mockImplementation(async (path:string) => path === "/api/meta" ? {} : compareData);
  render(<ComparePage />);
  await screen.findByTestId("comparison-order");

  fireEvent.click(screen.getByRole("button", { name: "查看 3 的詳情" }));
  compareIds.current = [2, 1];
  fireEvent.click(screen.getByRole("button", { name: "關閉" }));

  await waitFor(() => expect(apiMock).toHaveBeenLastCalledWith("/api/compare/personal", expect.objectContaining({
    body: JSON.stringify({ listing_ids: [2, 1], criteria: null }),
  })));
});

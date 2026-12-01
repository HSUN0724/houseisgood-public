import { useState } from "react";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import SearchPage from "@/app/search/page";
import { initialForm, type Form } from "@/lib/search-form";

const { run } = vi.hoisted(() => ({ run: vi.fn().mockResolvedValue(true) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: vi.fn() }) }));
vi.mock("@/components/ListingMap", () => ({ ListingMap: () => null }));
vi.mock("@/components/SearchProvider", () => ({
  useSearch: () => {
    const [form, setForm] = useState<Form>(initialForm);
    return { form, setForm, meta: { districts: [], furniture: {}, amenities: {}, rental_types: {} },
      criteria: null, result: null, resultVersion: 0, skeletonStage: "hidden", loading: false,
      reranking: false, error: "", openFilters: {}, toggleFilter: vi.fn(), run,
      rerank: vi.fn(), loadMeta: vi.fn() };
  },
}));

it("list sidebar groups cities, multi-selects districts and collapses on done", () => {
  vi.stubGlobal("matchMedia", vi.fn(() => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() })));
  render(<SearchPage />);
  const trigger = () => screen.getByRole("button", { name: /^行政區/ });
  expect(screen.queryByRole("dialog", { name: "行政區" })).toBeNull();

  fireEvent.click(trigger());
  const taipei = () => within(screen.getByRole("group", { name: "臺北市行政區" }));
  const newTaipei = () => within(screen.getByRole("group", { name: "新北市行政區" }));
  expect(taipei().getAllByRole("button")).toHaveLength(12);
  expect(newTaipei().getAllByRole("button")).toHaveLength(29);

  fireEvent.click(taipei().getByRole("button", { name: "大安區" }));
  fireEvent.click(newTaipei().getByRole("button", { name: "板橋區" }));
  expect(run.mock.lastCall?.[0].districts).toEqual(["大安區", "板橋區"]);
  expect(trigger().getAttribute("aria-label")).toBe("行政區：大安區、板橋區");

  const dialog = () => within(screen.getByRole("dialog", { name: "行政區" }));
  fireEvent.click(dialog().getByRole("button", { name: "清除全部" }));
  expect(run.mock.lastCall?.[0].districts).toEqual([]);
  expect(trigger().getAttribute("aria-label")).toBe("行政區：全部行政區");

  fireEvent.click(dialog().getByRole("button", { name: "完成選擇" }));
  expect(screen.queryByRole("dialog", { name: "行政區" })).toBeNull();
});

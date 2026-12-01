import { useState } from "react";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";
import { initialForm, toCriteria, type Form } from "@/lib/search-form";
import type { Meta, SearchPreferences } from "@/lib/types";
import { SearchFilterBar } from "./SearchFilterBar";

const meta: Meta = {
  districts: ["中正區", "大安區", "大同區"],
  rental_types: {
    "1": "整層住家",
    "2": "獨立套房",
    "3": "分租套房",
    "4": "雅房",
  },
  furniture: { window: "窗戶" },
  amenities: { has_elevator: "電梯", has_tv: "電視" },
  basic_item_keys: ["has_tv", "window"],
};

const preferences: SearchPreferences = { version: 1, priorities: [] };

function Harness({
  onApply,
}: {
  onApply: (next: Form, clearBounds?: boolean) => void;
}) {
  const [form, setForm] = useState<Form>(initialForm);
  return (
    <SearchFilterBar
      form={form}
      meta={meta}
      loading={false}
      openFilters={{ necessary: true, preferences: true }}
      onToggleFilter={() => {}}
      rankMeta={null}
      preferences={preferences}
      draftCriteria={toCriteria(form, 1)}
      overlaps={[]}
      reranking={false}
      onApply={(next, clearBounds) => {
        setForm(next);
        onApply(next, clearBounds);
      }}
      onFormChange={setForm}
      onReset={() => setForm(initialForm)}
      resultTotal={2}
      onPreferencesChange={() => {}}
      onClearRequired={() => {}}
      viewToggle={<span>view-toggle</span>}
    />
  );
}

const typeTrigger = () => screen.getByRole("button", { name: /房屋類型/ });
const filterTrigger = () => screen.getByRole("button", { name: /^篩選/ });
const districtTrigger = () => screen.getByRole("button", { name: /^行政區/ });

describe("SearchFilterBar", () => {
  test("hides rooms by default and while whole-floor listings are not selected", async () => {
    const user = userEvent.setup();
    const onApply = vi.fn();
    render(<Harness onApply={onApply} />);

    await user.click(typeTrigger());
    // 預設什麼都沒勾（＝全部類型）：不顯示格局，只提示要勾整層住家。
    expect(screen.queryByText("格局（僅限整層住家）")).toBeNull();
    expect(screen.getByText(/勾選整層住家後即可設定房／廳／衛/)).toBeTruthy();

    await user.click(screen.getByRole("checkbox", { name: "獨立套房" }));
    expect(onApply).toHaveBeenCalledWith(
      expect.objectContaining({ types: [2] }),
      undefined
    );
    expect(screen.queryByText("格局（僅限整層住家）")).toBeNull();
  });

  test("shows rooms again when a whole-floor listing is selected", async () => {
    const user = userEvent.setup();
    const onApply = vi.fn();
    render(<Harness onApply={onApply} />);

    await user.click(typeTrigger());
    await user.click(screen.getByRole("checkbox", { name: "整層住家" }));

    expect(onApply).toHaveBeenCalledWith(
      expect.objectContaining({ types: [1] }),
      undefined
    );
    expect(screen.getByText("格局（僅限整層住家）")).toBeTruthy();
  });

  test("room dropdowns apply immediately when changed", async () => {
    const user = userEvent.setup();
    const onApply = vi.fn();
    render(<Harness onApply={onApply} />);

    await user.click(typeTrigger());
    await user.click(screen.getByRole("checkbox", { name: "整層住家" }));
    await user.selectOptions(
      screen.getByRole("combobox", { name: "臥室至少數量" }),
      "2"
    );
    expect(onApply).toHaveBeenLastCalledWith(
      expect.objectContaining({ types: [1], bedrooms: "2" }),
      undefined
    );

    await user.selectOptions(
      screen.getByRole("combobox", { name: "臥室至少數量" }),
      ""
    );
    expect(onApply).toHaveBeenLastCalledWith(
      expect.objectContaining({ bedrooms: "" }),
      undefined
    );
  });

  test("district dropdown is multi-select and clears the map bounds", async () => {
    const user = userEvent.setup();
    const onApply = vi.fn();
    render(<Harness onApply={onApply} />);

    await user.click(districtTrigger());
    await user.click(screen.getByRole("button", { name: "中正區" }));
    expect(onApply).toHaveBeenLastCalledWith(
      expect.objectContaining({ districts: ["中正區"] }),
      true
    );

    await user.click(screen.getByRole("button", { name: "大安區" }));
    expect(onApply).toHaveBeenLastCalledWith(
      expect.objectContaining({ districts: ["中正區", "大安區"] }),
      true
    );

    await user.click(screen.getByRole("button", { name: "中正區" }));
    expect(onApply).toHaveBeenLastCalledWith(
      expect.objectContaining({ districts: ["大安區"] }),
      true
    );
    expect(districtTrigger().getAttribute("aria-label")).toBe(
      "行政區：大安區"
    );
  });

  test("the district clear button removes every district", async () => {
    const user = userEvent.setup();
    const onApply = vi.fn();
    render(<Harness onApply={onApply} />);

    await user.click(districtTrigger());
    await user.click(screen.getByRole("button", { name: "中正區" }));
    await user.click(
      within(screen.getByRole("dialog", { name: "行政區" })).getByRole("button", {
        name: "清除全部",
      })
    );

    expect(onApply).toHaveBeenLastCalledWith(
      expect.objectContaining({ districts: [] }),
      true
    );
    expect(districtTrigger().getAttribute("aria-label")).toBe(
      "行政區：全部行政區"
    );
  });

  test("the filter popover holds the three condition sections", async () => {
    const user = userEvent.setup();
    render(<Harness onApply={vi.fn()} />);

    await user.click(filterTrigger());

    expect(screen.getByText("1.哪些設施是一定要有的?")).toBeTruthy();
    expect(screen.getByText("2.你希望房子有哪些設備?")).toBeTruthy();
    expect(screen.getByText(/最在意哪些租屋條件/)).toBeTruthy();
  });
});


test("district groups show 12/29 districts and allow cross-city selection", async () => {
  const user = userEvent.setup();
  const onApply = vi.fn();
  render(<Harness onApply={onApply} />);
  await user.click(districtTrigger());
  const taipei = () => within(screen.getByRole("group", { name: "臺北市行政區" }));
  const newTaipei = () => within(screen.getByRole("group", { name: "新北市行政區" }));
  expect(taipei().getAllByRole("button")).toHaveLength(12);
  expect(newTaipei().getAllByRole("button")).toHaveLength(29);
  await user.click(taipei().getByRole("button", { name: "大安區" }));
  await user.click(newTaipei().getByRole("button", { name: "板橋區" }));
  expect(onApply).toHaveBeenLastCalledWith(
    expect.objectContaining({ city: undefined, districts: ["大安區", "板橋區"] }),
    true
  );
  const dialog = () => within(screen.getByRole("dialog", { name: "行政區" }));
  await user.click(dialog().getByRole("button", { name: "清除全部" }));
  expect(onApply).toHaveBeenLastCalledWith(expect.objectContaining({ districts: [] }), true);
  await user.click(dialog().getByRole("button", { name: "完成選擇" }));
  expect(screen.queryByRole("dialog", { name: "行政區" })).toBeNull();
});

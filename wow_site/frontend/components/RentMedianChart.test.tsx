import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { RentMedianChart } from "./RentMedianChart";
import type { RentComparison } from "@/lib/types";

const data: RentComparison = {
  items: [
    { district: "大安區", median: 25000, count: 20 },
    { district: "中山區", median: 15000, count: 10 },
    { district: "信義區", median: null, count: 0 },
  ],
  rental_types: ["獨立套房"],
  scope: "資料來源：現有 591 刊登資料",
  note: "測試統計範圍說明",
};

describe("RentMedianChart", () => {
  it("shows simple equipment labels, medians and counts while hiding technical metadata", () => {
    const { container } = render(<RentMedianChart data={{
      ...data, group_by: "equipment", equipment_label: "洗衣機", districts: ["大安區"],
      median_difference: 10000,
      note: "未確認有設備不代表沒有設備；不能推論因果。",
      scope: "YOLO 信心門檻 0.5，去重，線性插值計算 P25/P75。",
      items: [
        { equipment_status: "有設備證據", median: 20000, count: 3, p25: 15000, p75: 35000 },
        { equipment_status: "未確認有設備", median: 10000, count: 2, p25: 9500, p75: 10500 },
      ],
    }} />);
    expect(screen.getByText("洗衣機租金中位數（元／月）")).toBeTruthy();
    expect(screen.getAllByText("確認有設備")).toHaveLength(2);
    expect(screen.getAllByText("未確認有設備")).toHaveLength(2);
    expect(screen.getByText("3 間房源")).toBeTruthy();
    expect(screen.getByText("20,000")).toBeTruthy();
    expect(screen.getByText("未確認有設備不代表實際沒有；租金也會受到行政區、房型、坪數及屋齡影響。")).toBeTruthy();
    fireEvent.mouseEnter(screen.getByLabelText(/^確認有設備：月租金/));
    expect(screen.getByRole("tooltip").textContent).toContain("20,000 元／月");
    expect(container.textContent).not.toMatch(/P25|P75|中位數差|YOLO|信心|插值|去重|有設備證據/);
  });

  it("does not draw an empty equipment group or invent a median difference", () => {
    render(<RentMedianChart data={{
      ...data, group_by: "equipment", equipment_label: "冰箱", median_difference: null,
      items: [{ equipment_status: "有設備證據", median: null, count: 0, p25: null, p75: null }],
    }} />);
    expect(screen.getByText("目前查無符合統計範圍的租金資料。")).toBeTruthy();
    expect(screen.getByLabelText("確認有設備：無資料（0 間）")).toBeTruthy();
    expect(screen.queryByText(/中位數差/)).toBeNull();
  });

  it("groups paired bars by rental type and marks insufficient samples without zero bars", () => {
    render(<RentMedianChart data={{
      ...data, group_by: "equipment", equipment_label: "洗衣機", min_sample_count: 10,
      rental_types: ["整層住家", "獨立套房"],
      items: [
        { equipment_status: "有設備證據", rental_type: "整層住家", median: 50000, count: 20, p25: 40000, p75: 60000 },
        { equipment_status: "未確認有設備", rental_type: "整層住家", median: 40000, count: 15, p25: 30000, p75: 50000 },
        { equipment_status: "有設備證據", rental_type: "獨立套房", median: 99999, count: 2, p25: 99999, p75: 99999 },
        { equipment_status: "未確認有設備", rental_type: "獨立套房", median: null, count: 0, p25: null, p75: null },
      ],
    }} />);
    expect(screen.getByText("整層住家")).toBeTruthy();
    expect(screen.getByText("獨立套房")).toBeTruthy();
    expect(screen.getByText("50,000")).toBeTruthy();
    const insufficient = screen.getByLabelText("獨立套房，確認有設備：樣本不足（2 間）");
    expect(insufficient.querySelector("[style]")).toBeNull();
    expect(screen.queryByText("99,999")).toBeNull();
    expect(screen.getByLabelText("獨立套房，未確認有設備：無資料（0 間）").querySelector("[style]")).toBeNull();
    fireEvent.mouseEnter(screen.getByLabelText(/^整層住家，確認有設備：月租金/));
    expect(screen.getByRole("tooltip").textContent).toContain("50,000 元／月");
  });

  it("shows sorted medians, scope, missing districts and hover/focus values", () => {
    const { container } = render(<RentMedianChart data={data} />);
    const rows = container.querySelectorAll('[tabindex="0"]');
    expect(rows[0].textContent).toContain("中山區");
    expect(screen.getByText("25,000")).toBeTruthy();
    expect(screen.getByText(/查無資料：信義區/)).toBeTruthy();
    expect(screen.getByText(data.scope)).toBeTruthy();
    expect(screen.getByText(data.note)).toBeTruthy();
    expect(screen.getByText("房型：獨立套房")).toBeTruthy();
    fireEvent.mouseEnter(rows[0]);
    expect(screen.getByRole("tooltip").textContent).toContain("15,000 元／月，樣本 10 筆");
    fireEvent.mouseLeave(rows[0]);
    expect(screen.queryByRole("tooltip")).toBeNull();
    fireEvent.focus(rows[1]);
    expect(screen.getByRole("tooltip").textContent).toContain("25,000");
    fireEvent.blur(rows[1]);
    expect(screen.queryByRole("tooltip")).toBeNull();
  });

  it("shows an empty message instead of bars when no data exists", () => {
    const { container } = render(<RentMedianChart data={{ ...data, items: [data.items[2]] }} />);
    expect(screen.getByText("目前查無符合統計範圍的租金資料。")).toBeTruthy();
    expect(container.querySelector('[tabindex="0"]')).toBeNull();
  });

  it("reuses the chart for rental types with vertical bars, axes and sample counts", () => {
    const { container } = render(<RentMedianChart data={{
      ...data, group_by: "rental_type", districts: ["大安區"],
      rental_types: ["整層住家", "獨立套房", "雅房"],
      items: [
        { rental_type: "整層住家", median: 30000, count: 20 },
        { rental_type: "獨立套房", median: 15000, count: 10 },
        { rental_type: "雅房", median: null, count: 0 },
      ],
    }} />);
    expect(screen.getByText("不同房型租金中位數（元／月）")).toBeTruthy();
    expect(screen.getByText("行政區：大安區")).toBeTruthy();
    expect(screen.getByLabelText("X 軸：房型")).toBeTruthy();
    expect(screen.getByLabelText("Y 軸：租金中位數（元／月）")).toBeTruthy();
    expect(screen.getByText("樣本 10 筆")).toBeTruthy();
    expect(screen.getByText(/查無資料：雅房/)).toBeTruthy();
    const rows = container.querySelectorAll('[tabindex="0"]');
    expect(rows.length).toBe(2);
    expect(rows[0].textContent).toContain("獨立套房");
    const bar = rows[0].querySelector('[style]') as HTMLElement;
    expect(bar.style.height).toBe("50%");
    fireEvent.mouseEnter(rows[0]);
    expect(screen.getByRole("tooltip").textContent).toContain("獨立套房：15,000 元／月，樣本 10 筆");
  });

  it("handles rental types with no samples without rendering axes or bars", () => {
    render(<RentMedianChart data={{
      ...data, group_by: "rental_type", districts: ["大安區"],
      items: [{ rental_type: "雅房", median: null, count: 0 }],
    }} />);
    expect(screen.getByText("目前查無符合統計範圍的租金資料。")).toBeTruthy();
    expect(screen.queryByLabelText("X 軸：房型")).toBeNull();
  });
});

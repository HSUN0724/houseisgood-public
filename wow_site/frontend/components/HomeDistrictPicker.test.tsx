import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { expect, test } from "vitest";
import { HomeDistrictPicker } from "./HomeDistrictPicker";

function Picker() {
  const [value, setValue] = useState("");
  return <form className="relative"><label htmlFor="home-place">想住哪裡</label>
    <HomeDistrictPicker value={value} onChange={setValue} districts={["大安區", "中山區", "信義區", "板橋區", "新店區"]} />
    <button type="submit">搜尋</button></form>;
}

test("行政區清單可篩選、滑鼠選取，選取後保留文字並收合", async () => {
  const user = userEvent.setup();
  render(<Picker />);
  const input = screen.getByRole("combobox", { name: "想住哪裡" });
  await user.click(input);
  expect(screen.getAllByRole("option").map((option) => option.textContent)).toEqual(["台北市", "新北市"]);
  await user.click(screen.getByRole("option", { name: "台北市" }));
  expect(screen.queryByRole("option", { name: "板橋區" })).toBeNull();
  expect(screen.getAllByRole("option")).toHaveLength(3);
  await user.type(input, "中");
  expect(screen.getAllByRole("option")).toHaveLength(1);
  await user.click(screen.getByRole("option", { name: "中山區" }));
  expect((input as HTMLInputElement).value).toBe("中山區");
  expect(screen.queryByRole("listbox")).toBeNull();
});

test("方向鍵與 Enter 可選取，Escape 與移出焦點可收合", async () => {
  const user = userEvent.setup();
  render(<Picker />);
  const input = screen.getByRole("combobox");
  await user.click(input);
  await user.keyboard("{ArrowDown}{Enter}");
  await user.keyboard("{ArrowDown}{ArrowDown}{Enter}");
  expect((input as HTMLInputElement).value).toBe("中山區");
  expect(screen.queryByRole("listbox")).toBeNull();
  await user.click(screen.getByRole("button", { name: "展開行政區選單" }));
  await user.keyboard("{Escape}");
  expect(screen.queryByRole("listbox")).toBeNull();
  await user.click(screen.getByRole("button", { name: "展開行政區選單" }));
  await user.tab();
  await user.tab();
  await user.tab();
  expect(screen.queryByRole("listbox")).toBeNull();
});

test("選擇新北市只顯示所屬行政區，並能切換回台北市", async () => {
  const user = userEvent.setup();
  render(<Picker />);
  await user.click(screen.getByRole("combobox"));
  await user.click(screen.getByRole("option", { name: "新北市" }));
  expect(screen.getByRole("option", { name: "板橋區" })).toBeTruthy();
  expect(screen.queryByRole("option", { name: "大安區" })).toBeNull();
  await user.click(screen.getByRole("button", { name: "重新選擇縣市" }));
  await user.click(screen.getByRole("option", { name: "台北市" }));
  expect(screen.getByRole("option", { name: "大安區" })).toBeTruthy();
});

import { useState } from "react";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";
import { DistrictMultiSelect } from "./DistrictMultiSelect";

function Harness() {
  const [value, setValue] = useState<string[]>([]);
  return <DistrictMultiSelect value={value} onChange={setValue} />;
}

it("collapses on Escape and summarizes more than two selections", () => {
  render(<Harness />);
  fireEvent.click(screen.getByRole("button", { name: /^行政區/ }));

  const taipei = () => within(screen.getByRole("group", { name: "臺北市行政區" }));
  for (const name of ["大安區", "中山區", "信義區"]) {
    fireEvent.click(taipei().getByRole("button", { name }));
  }

  const trigger = screen.getByRole("button", { name: "行政區：3 個行政區" });
  expect(within(trigger).getByText("大安區")).toBeTruthy();
  expect(within(trigger).getByText("+1")).toBeTruthy();

  fireEvent.keyDown(document, { key: "Escape" });
  expect(screen.queryByRole("dialog", { name: "行政區" })).toBeNull();
});

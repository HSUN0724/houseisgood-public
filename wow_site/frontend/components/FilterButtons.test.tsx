import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { RoomSelect } from "./FilterButtons";

describe("RoomSelect", () => {
  it("shows 不限 and no filter when the value is empty", () => {
    render(<RoomSelect label="臥室" unit="房" value="" onChange={() => {}} />);

    const select = screen.getByRole("combobox", {
      name: "臥室至少數量",
    }) as HTMLSelectElement;

    expect(select.value).toBe("");
    expect(select.selectedOptions[0].textContent).toBe("不限");
  });

  it("applies the selected quantity immediately", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<RoomSelect label="臥室" unit="房" value="" onChange={onChange} />);

    await user.selectOptions(
      screen.getByRole("combobox", { name: "臥室至少數量" }),
      "2"
    );

    expect(onChange).toHaveBeenLastCalledWith("2");
  });
});

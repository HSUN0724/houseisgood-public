import { useState } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";
import { withTypedMax } from "@/lib/rent-range";
import { RentRange } from "./RentRange";

const inline = () => screen.getByRole("textbox", { name: "租金上限" });

const amounts = () => [
  screen.getByRole("textbox", { name: /最低租金/ }),
  screen.getByRole("textbox", { name: /最高租金/ }),
];

const openPanel = () => screen.getByRole("button", { name: "詳細租金設定" });

function Harness() {
  const [bounds, setBounds] = useState({ min: "", max: "" });
  return (
    <RentRange
      min={bounds.min}
      max={bounds.max}
      onChangeMax={(max) =>
        setBounds((current) => withTypedMax(current.min, max))
      }
      onApply={(min, max) => setBounds({ min, max })}
    />
  );
}

describe("RentRange", () => {
  test("typing a rent means a max-only range and formats on blur", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    await user.type(inline(), "20000");
    expect((inline() as HTMLInputElement).value).toBe("20000");
    expect(screen.getByText("元以下")).toBeTruthy();

    await user.tab();
    expect((inline() as HTMLInputElement).value).toBe("20,000");
  });

  test("shows an existing lower bound next to the label", () => {
    render(
      <RentRange min="10000" max="" onApply={vi.fn()} onChangeMax={vi.fn()} />
    );

    expect(screen.getByText(/下限 10,000 元/)).toBeTruthy();
    expect((inline() as HTMLInputElement).value).toBe("");
  });

  test("preset fills both bounds and applies them", async () => {
    const user = userEvent.setup();
    const onApply = vi.fn();
    render(
      <RentRange min="" max="" onApply={onApply} onChangeMax={vi.fn()} />
    );

    await user.click(openPanel());
    await user.click(screen.getByRole("button", { name: "1～1.5 萬" }));

    expect(
      screen
        .getByRole("button", { name: "1～1.5 萬" })
        .getAttribute("aria-pressed")
    ).toBe("true");
    const [low, high] = amounts();
    expect((low as HTMLInputElement).value).toBe("10,000");
    expect((high as HTMLInputElement).value).toBe("15,000");

    await user.click(screen.getByRole("button", { name: "套用條件" }));
    expect(onApply).toHaveBeenCalledWith("10000", "15000");
  });

  test("applying the popover overrides what was typed", async () => {
    const user = userEvent.setup();
    const onApply = vi.fn();
    render(
      <RentRange min="" max="" onApply={onApply} onChangeMax={vi.fn()} />
    );

    await user.type(inline(), "20000");
    await user.click(openPanel());
    await user.click(screen.getByRole("button", { name: "2～2.5 萬" }));
    await user.click(screen.getByRole("button", { name: "套用條件" }));

    expect(onApply).toHaveBeenCalledWith("20000", "25000");
  });

  test("typing keeps raw digits and blocks a range under 1,000", async () => {
    const user = userEvent.setup();
    const onApply = vi.fn();
    render(
      <RentRange min="" max="" onApply={onApply} onChangeMax={vi.fn()} />
    );

    await user.click(openPanel());
    const [low, high] = amounts();
    await user.type(low, "20000");
    expect((low as HTMLInputElement).value).toBe("20000");
    await user.type(high, "20500");
    expect((high as HTMLInputElement).value).toBe("20500");
    expect(screen.getByText(/至少差 1,000 元/)).toBeTruthy();
    const apply = screen.getByRole("button", {
      name: "套用條件",
    }) as HTMLButtonElement;
    expect(apply.disabled).toBe(true);
    expect(onApply).not.toHaveBeenCalled();
  });

  test("knobs follow the applied bounds on the 0–50,000 track", async () => {
    const user = userEvent.setup();
    render(
      <RentRange min="" max="" onApply={vi.fn()} onChangeMax={vi.fn()} />
    );

    await user.click(openPanel());
    await user.click(screen.getByRole("button", { name: "1～1.5 萬" }));

    const knobs = document.querySelectorAll<HTMLElement>(".range-knob");
    expect(knobs.length).toBe(2);
    expect(knobs[0].style.left).toBe("20%");
    expect(knobs[1].style.left).toBe("30%");
  });

  test("Escape closes without applying the draft", async () => {
    const user = userEvent.setup();
    const onApply = vi.fn();
    render(
      <RentRange
        min="10000"
        max=""
        onApply={onApply}
        onChangeMax={vi.fn()}
      />
    );

    await user.click(openPanel());
    await user.click(screen.getByRole("button", { name: "2～2.5 萬" }));
    await user.keyboard("{Escape}");

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(onApply).not.toHaveBeenCalled();

    await user.click(openPanel());
    const [low, high] = amounts();
    expect((low as HTMLInputElement).value).toBe("10,000");
    expect((high as HTMLInputElement).value).toBe("");
  });
});

test("unlimited handles update amounts and the applied filter", async () => {
  const user = userEvent.setup();
  const onApply = vi.fn();
  render(<RentRange min="" max="" onApply={onApply} onChangeMax={vi.fn()} />);
  await user.click(openPanel());
  fireEvent.change(screen.getByRole("slider", { name: "最低租金" }), { target: { value: "10000" } });
  fireEvent.change(screen.getByRole("slider", { name: "最高租金" }), { target: { value: "30000" } });
  expect(amounts()[0]).toHaveProperty("value", "10,000");
  expect(amounts()[1]).toHaveProperty("value", "30,000");
  await user.click(screen.getByRole("button", { name: "套用條件" }));
  expect(onApply).toHaveBeenCalledWith("10000", "30000");
});

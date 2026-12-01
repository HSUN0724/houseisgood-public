import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { CompareTable } from "@/components/CompareTable";
import { compareItem } from "./__fixtures__/system-compare";

const items = [compareItem(1, 80), compareItem(2, 60)];

describe("CompareTable 查看詳情", () => {
  it("opens the detail popup through onOpenDetail when provided", () => {
    const onOpenDetail = vi.fn();
    render(<CompareTable items={items} furniture={{}} variant="page" onOpenDetail={onOpenDetail} />);

    const buttons = screen.getAllByRole("button", { name: /的詳情$/ });
    expect(buttons).toHaveLength(2);
    expect(screen.queryByRole("link", { name: "查看詳情" })).toBeNull();

    fireEvent.click(buttons[1]);
    expect(onOpenDetail).toHaveBeenCalledWith(items[1]);
  });

  it("falls back to linking to the detail page", () => {
    render(<CompareTable items={items} furniture={{}} />);

    const links = screen.getAllByRole("link", { name: "查看詳情" });
    expect(links.map((link) => link.getAttribute("href"))).toEqual(["/listing/1", "/listing/2"]);
  });
});

import { fireEvent, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { PageFoliage } from "./PageFoliage";

const { pathname } = vi.hoisted(() => ({ pathname: vi.fn() }));
vi.mock("next/navigation", () => ({ usePathname: pathname }));

describe("PageFoliage", () => {
  beforeEach(() => {
    pathname.mockReturnValue("/search");
    vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
    vi.stubGlobal("scrollY", 0);
    vi.stubGlobal("innerHeight", 800);
    vi.spyOn(document.documentElement, "scrollHeight", "get").mockReturnValue(2000);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it.each(["/search", "/landlord"])("uses the original asset on both sides and only appears at the scrolled page bottom (%s)", (route) => {
    pathname.mockReturnValue(route);
    const { container } = render(<PageFoliage />);
    const decoration = container.firstElementChild!;
    expect(decoration.getAttribute("data-visible")).toBe("false");
    const images = Array.from(container.querySelectorAll("img"));
    expect(images).toHaveLength(2);
    expect(images.every((image) => image.getAttribute("src") === "/decor/user-leaf-corner.png")).toBe(true);
    vi.stubGlobal("scrollY", 600);
    fireEvent.scroll(window);
    expect(decoration.getAttribute("data-visible")).toBe("false");
    vi.stubGlobal("scrollY", 1200);
    fireEvent.scroll(window);
    expect(decoration.getAttribute("data-visible")).toBe("true");
    vi.stubGlobal("scrollY", 0);
    fireEvent.scroll(window);
    expect(decoration.getAttribute("data-visible")).toBe("false");
  });

  it.each(["/login", "/register", "/forgot-password", "/reset-password"])("does not render on %s", (route) => {
    pathname.mockReturnValue(route);
    const { container } = render(<PageFoliage />);
    expect(container.childElementCount).toBe(0);
  });
});

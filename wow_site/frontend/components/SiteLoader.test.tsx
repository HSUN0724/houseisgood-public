import { act, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SiteLoader } from "./SiteLoader";

describe("SiteLoader", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("至少顯示 1.2 秒，淡出後移除", () => {
    vi.useFakeTimers();
    render(<SiteLoader />);

    expect(screen.getByRole("status")).toBeTruthy();

    act(() => {
      vi.advanceTimersByTime(1199);
    });
    expect(screen.getByRole("status")).toBeTruthy();

    act(() => {
      vi.advanceTimersByTime(501 + 500);
    });
    expect(screen.queryByRole("status")).toBeNull();
  });
});

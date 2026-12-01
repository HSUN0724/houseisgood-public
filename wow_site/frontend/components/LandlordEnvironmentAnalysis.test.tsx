import { act, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LandlordEnvironmentAnalysis } from "./LandlordEnvironmentAnalysis";
const { apiMock } = vi.hoisted(() => ({ apiMock: vi.fn() }));
vi.mock("@/lib/api", () => ({ api: apiMock }));
const part = (status = "done") => ({ status, tier: null, confirmed: false, evidence: [] });
const result = () => ({ enabled: true, equipment_status: "done", renovation: { ...part(), tier: "standard" }, bathroom: part() });

describe("landlord environment analysis, mocked APIs only", () => {
  beforeEach(() => { apiMock.mockReset(); });
  it("does not request disabled analysis and keeps equipment usable", () => {
    render(<LandlordEnvironmentAnalysis houseId={1} enabled={false} equipmentStatus="done" />);
    expect(apiMock).not.toHaveBeenCalled();
    expect(screen.getByText("🛋️ 家具設備辨識")).toBeTruthy();
    expect(screen.getByText("已完成")).toBeTruthy();
    expect(screen.getByText(/尚未開放，不影響設備確認/)).toBeTruthy();
  });
  it("renders saved tiers and positive photo evidence without technical details", async () => {
    apiMock.mockResolvedValue({ ...result(), bathroom: { ...part(), confirmed: true, evidence: [{ url: "/mock-evidence.jpg" }] } });
    render(<LandlordEnvironmentAnalysis houseId={1} enabled equipmentStatus="done" />);
    expect(await screen.findByText("中等裝潢")).toBeTruthy();
    expect(screen.getByText("照片有乾濕分離證據")).toBeTruthy();
    expect(screen.getByAltText("乾濕分離照片證據")).toHaveProperty("src", expect.stringContaining("mock-evidence.jpg"));
    expect(document.body.textContent).not.toMatch(/YOLO|SigLIP|DINOv2|0\.6|%/);
    expect(apiMock.mock.calls.every(([, init]) => !init?.method)).toBe(true);
  });
  it("never interprets checked or failed bathroom as absence and retains successful renovation", async () => {
    apiMock.mockResolvedValue({ ...result(), bathroom: part("failed") });
    render(<LandlordEnvironmentAnalysis houseId={1} enabled equipmentStatus="done" />);
    await screen.findByText("中等裝潢");
    expect(screen.getByText("分析失敗")).toBeTruthy();
    expect(screen.getByText("未確認")).toBeTruthy();
    expect(screen.queryByText("沒有乾濕分離")).toBeNull();
  });
  it("polls independently after furniture completes, and stops once both environment jobs complete", async () => {
    vi.useFakeTimers();
    apiMock.mockResolvedValueOnce({ ...result(), renovation: part("running"), bathroom: part("pending") }).mockResolvedValue(result());
    const view = render(<LandlordEnvironmentAnalysis houseId={1} enabled equipmentStatus="done" />);
    try {
      await act(async () => {});
      expect(screen.getByText("分析中")).toBeTruthy();
      await act(async () => { await vi.advanceTimersByTimeAsync(2500); });
      expect(screen.getByText("中等裝潢")).toBeTruthy();
      await act(async () => { await vi.advanceTimersByTimeAsync(10000); });
      expect(apiMock).toHaveBeenCalledTimes(2);
    } finally { view.unmount(); vi.useRealTimers(); }
  });
  it("stops waiting after two minutes", async () => {
    vi.useFakeTimers();
    apiMock.mockResolvedValue({ ...result(), bathroom: part("pending") });
    const view = render(<LandlordEnvironmentAnalysis houseId={1} enabled equipmentStatus="done" />);
    try {
      await act(async () => { await vi.advanceTimersByTimeAsync(122500); });
      expect(screen.getByText(/可稍後再次查看/)).toBeTruthy();
      const calls = apiMock.mock.calls.length;
      await act(async () => { await vi.advanceTimersByTimeAsync(10000); });
      expect(apiMock).toHaveBeenCalledTimes(calls);
    } finally { view.unmount(); vi.useRealTimers(); }
  });
  it("handles API failure and does not replace a newer house with an old response", async () => {
    let oldResolve: (value: unknown) => void = () => {};
    apiMock.mockImplementation((path) => path.includes("/1/") ? new Promise((resolve) => { oldResolve = resolve; }) : Promise.resolve(result()));
    const view = render(<LandlordEnvironmentAnalysis houseId={1} enabled equipmentStatus="done" />);
    view.rerender(<LandlordEnvironmentAnalysis houseId={2} enabled equipmentStatus="done" />);
    await screen.findByText("中等裝潢");
    await act(async () => { oldResolve({ ...result(), renovation: { ...part(), tier: "premium" } }); });
    expect(screen.queryByText("高階裝潢")).toBeNull();
    apiMock.mockRejectedValue(new Error("unavailable"));
    view.rerender(<LandlordEnvironmentAnalysis houseId={3} enabled equipmentStatus="failed" />);
    await waitFor(() => expect(screen.getByText(/暫時無法讀取/)).toBeTruthy());
  });
});

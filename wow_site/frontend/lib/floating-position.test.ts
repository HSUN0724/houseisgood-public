import { afterEach, describe, expect, it } from "vitest";

import {
  clampBottom,
  clampLeft,
  DOCK_STORAGE_KEY,
  dragLayout,
  loadDock,
  saveDock,
  sideFor,
  verticalLayout,
} from "./floating-position";

describe("clamp", () => {
  it("keeps the dragged launcher inside the screen", () => {
    // 左右可以貼齊邊緣：0 ～ 1280-64。
    expect(clampLeft(-40, 1280)).toBe(0);
    expect(clampLeft(5000, 1280)).toBe(1216);
    expect(clampBottom(-10, 800)).toBe(8);
    expect(clampBottom(5000, 800)).toBe(728);
    expect(clampBottom(300.6, 800)).toBe(301);
  });
});

describe("sideFor", () => {
  it("docks to the half of the screen the launcher's centre is in", () => {
    // 按鈕中心 = left + 32；畫面中線 640。
    expect(sideFor(100, 1280)).toBe("left");
    expect(sideFor(607, 1280)).toBe("left");
    expect(sideFor(608, 1280)).toBe("right");
  });
});

describe("verticalLayout", () => {
  it("opens the panel above when the launcher is in the lower half", () => {
    const layout = verticalLayout(100, 800);

    expect(layout.below).toBe(false);
    expect(layout.launcher).toEqual({ bottom: 100 });
    expect(layout.panel).toMatchObject({ bottom: 100 + 64 + 12, top: "auto" });
    // 按鈕頂端在 800-100-64=636，上方剩 636-12-16。
    expect(layout.panel.maxHeight).toBe(576);
    expect(verticalLayout(300, 800).panel.maxHeight).toBe(800 - 300 - 64 - 12 - 16);
  });

  it("opens the panel below when the launcher is in the upper half", () => {
    // 按鈕頂端在 800-650-64=86。
    const layout = verticalLayout(650, 800);

    expect(layout.below).toBe(true);
    expect(layout.panel).toMatchObject({ top: 86 + 64 + 12, bottom: "auto" });
    expect(layout.bubble).toMatchObject({ top: 86 + 64 + 12 });
    expect(layout.panel.maxHeight).toBe(576);
  });
});

describe("saved dock", () => {
  afterEach(() => localStorage.clear());

  it("defaults to bottom-right and remembers side and height", () => {
    expect(loadDock()).toEqual({ side: "right", bottom: null });
    saveDock({ side: "left", bottom: 320 });
    expect(loadDock()).toEqual({ side: "left", bottom: 320 });

    localStorage.setItem(DOCK_STORAGE_KEY, "{broken");
    expect(loadDock()).toEqual({ side: "right", bottom: null });
    localStorage.setItem(DOCK_STORAGE_KEY, JSON.stringify({ side: "top", bottom: "x" }));
    expect(loadDock()).toEqual({ side: "right", bottom: null });
  });
});

describe("dragLayout", () => {
  const VIEW = { width: 1280, height: 800 };
  const WIDTHS = { panel: 384, bubble: 300 };

  it("keeps panel and bubble aligned with the launcher on the right half", () => {
    // 按鈕 left 900：右緣離畫面右邊 1280-900-64=316；離下緣 100 → 開在上方。
    const layout = dragLayout({ left: 900, bottom: 100 }, VIEW, WIDTHS);

    expect(layout.side).toBe("right");
    expect(layout.below).toBe(false);
    expect(layout.bubble).toMatchObject({ right: 316, left: "auto", bottom: 176 });
    expect(layout.panel).toMatchObject({ right: 316, left: "auto", bottom: 176 });
  });

  it("switches to left alignment and opens below on the upper-left", () => {
    const layout = dragLayout({ left: 200, bottom: 650 }, VIEW, WIDTHS);

    expect(layout.side).toBe("left");
    expect(layout.below).toBe(true);
    expect(layout.bubble).toMatchObject({ left: 200, right: "auto", top: 800 - 650 - 64 + 64 + 12 });
  });

  it("pushes a wide panel back inside the screen", () => {
    // 手機 375 寬、按鈕 left 100：343 寬的對話視窗最多只能從 16 開始；
    // 300 寬的泡泡最多從 375-300-16=59 開始。
    const layout = dragLayout({ left: 100, bottom: 100 }, { width: 375, height: 667 }, { panel: 343, bubble: 300 });

    expect(layout.side).toBe("left");
    expect(layout.panel).toMatchObject({ left: 16 });
    expect(layout.bubble).toMatchObject({ left: 59 });
  });
});

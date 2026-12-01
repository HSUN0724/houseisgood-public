import type { CSSProperties } from "react";

/**
 * AI 小助手（FloatingChat）的拖曳與停靠。
 *
 * 拖曳時按鈕跟著游標自由移動；放開後只在水平方向吸附到畫面左側或右側
 * （依按鈕中心落在哪一半），高度則留在放開的地方。
 *
 * 高度以「按鈕離畫面下緣的距離」記錄；`bottom` 為 null 表示沒拖過，
 * 元件沿用原本貼底部的 class，外觀與以前相同。
 */
export type ChatSide = "left" | "right";
export type ChatDock = { side: ChatSide; bottom: number | null };
export type Viewport = { width: number; height: number };

export const LAUNCHER_SIZE = 64;
/** 拖曳中按鈕離畫面上下緣至少留多少；左右則可以貼齊（停靠時就是貼齊邊緣）。 */
export const EDGE = 8;
/** 按鈕與對話視窗、提示泡泡之間的距離。 */
export const GAP = 12;
/** 對話視窗離畫面上下緣至少留多少。 */
const PANEL_EDGE = 16;
/** 對話視窗最高（對齊原本的 36rem）。 */
const PANEL_MAX_HEIGHT = 576;
/** 移動超過幾像素才算拖曳；比這小就當成點擊。 */
export const DRAG_THRESHOLD = 5;

export const DEFAULT_DOCK: ChatDock = { side: "right", bottom: null };
export const DOCK_STORAGE_KEY = "wow.floatingChat.dock";

/**
 * 不含捲軸的可視範圍。固定定位（`position: fixed`）的 left／right 從捲軸
 * 內側算起；`window.innerWidth` 含捲軸，用它算會讓按鈕一按下去就跳一下。
 */
export function visibleViewport(): Viewport {
  const root = document.documentElement;
  return {
    width: root.clientWidth || window.innerWidth,
    height: root.clientHeight || window.innerHeight,
  };
}

function clamp(value: number, min: number, max: number): number {
  return Math.round(Math.min(Math.max(value, min), Math.max(min, max)));
}

/** 拖曳中按鈕的 left（px），限制在畫面內，可以貼齊左右邊緣。 */
export function clampLeft(left: number, width: number): number {
  return clamp(left, 0, width - LAUNCHER_SIZE);
}

/** 按鈕離下緣的距離（px），限制在畫面內。 */
export function clampBottom(bottom: number, height: number): number {
  return clamp(bottom, EDGE, height - LAUNCHER_SIZE - EDGE);
}

/** 放開時要貼哪一側：按鈕中心在左半邊就靠左。 */
export function sideFor(left: number, width: number): ChatSide {
  return left + LAUNCHER_SIZE / 2 < width / 2 ? "left" : "right";
}

export function loadDock(): ChatDock {
  try {
    const raw = window.localStorage.getItem(DOCK_STORAGE_KEY);
    if (!raw) return DEFAULT_DOCK;
    const value = JSON.parse(raw) as Partial<ChatDock>;
    const side: ChatSide = value.side === "left" ? "left" : "right";
    const bottom =
      typeof value.bottom === "number" && Number.isFinite(value.bottom) ? value.bottom : null;
    return { side, bottom };
  } catch {
    return DEFAULT_DOCK;
  }
}

export function saveDock(dock: ChatDock): void {
  try {
    window.localStorage.setItem(DOCK_STORAGE_KEY, JSON.stringify(dock));
  } catch {
    // 無法寫入（私密瀏覽等）時只在這次瀏覽期間生效。
  }
}

export type VerticalLayout = {
  launcher: CSSProperties;
  panel: CSSProperties;
  bubble: CSSProperties;
  /** 按鈕在畫面上半部：對話視窗與泡泡開在按鈕下方。 */
  below: boolean;
};

/**
 * 依按鈕高度排出按鈕、對話視窗與提示泡泡的垂直位置（水平由停靠側的 class 決定）。
 * 按鈕在下半部就開在上方、上半部就開在下方；視窗高度不超過剩下的空間。
 */
export function verticalLayout(bottom: number, height: number): VerticalLayout {
  const launcherTop = height - bottom - LAUNCHER_SIZE;
  const below = launcherTop + LAUNCHER_SIZE / 2 < height / 2;
  const vertical: CSSProperties = below
    ? { top: launcherTop + LAUNCHER_SIZE + GAP, bottom: "auto" }
    : { bottom: bottom + LAUNCHER_SIZE + GAP, top: "auto" };
  const room = below
    ? height - (launcherTop + LAUNCHER_SIZE + GAP) - PANEL_EDGE
    : launcherTop - GAP - PANEL_EDGE;
  return {
    launcher: { bottom },
    panel: { ...vertical, maxHeight: Math.max(160, Math.min(PANEL_MAX_HEIGHT, room)) },
    bubble: vertical,
    below,
  };
}

export type DragLayout = {
  side: ChatSide;
  below: boolean;
  panel: CSSProperties;
  bubble: CSSProperties;
};

/**
 * 拖曳中讓對話視窗與提示泡泡跟著按鈕：依按鈕目前在左半或右半決定對齊哪一側，
 * 上下則同 {@link verticalLayout}。寬度放不下時往內推，不超出畫面。
 */
export function dragLayout(
  at: { left: number; bottom: number },
  viewport: Viewport,
  widths: { panel: number; bubble: number }
): DragLayout {
  const side = sideFor(at.left, viewport.width);
  const vertical = verticalLayout(at.bottom, viewport.height);
  const horizontal = (width: number): CSSProperties => {
    const offset = side === "right" ? viewport.width - at.left - LAUNCHER_SIZE : at.left;
    const clamped = Math.min(
      Math.max(offset, PANEL_EDGE),
      Math.max(PANEL_EDGE, viewport.width - width - PANEL_EDGE)
    );
    return side === "right" ? { right: clamped, left: "auto" } : { left: clamped, right: "auto" };
  };
  return {
    side,
    below: vertical.below,
    panel: { ...vertical.panel, ...horizontal(widths.panel) },
    bubble: { ...vertical.bubble, ...horizontal(widths.bubble) },
  };
}

import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/promos", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/promos")>();
  return { ...actual, fetchPromos: vi.fn() };
});

import { PromoCarousel } from "@/components/PromoCarousel";
import { fetchPromos, PROMO_INTERVAL_MS, type PromoSlide } from "@/lib/promos";

const load = vi.mocked(fetchPromos);

const SLIDES: PromoSlide[] = [
  { id: 1, title: "房東免費刊登", image_url: "http://s3/promo/1.png", description: null, link_url: "/landlord" },
  { id: 2, title: "合作夥伴", image_url: "http://s3/promo/2.png", description: null, link_url: "https://partner.example" },
  { id: 3, title: "沒有連結", image_url: "http://s3/promo/3.png", description: null, link_url: null },
];

function activeTitle(): string | null {
  const current = screen
    .getAllByRole("button", { name: /^顯示第/ })
    .find((button) => button.getAttribute("aria-current") === "true");
  return current?.getAttribute("aria-label") ?? null;
}

async function renderLoaded(slides = SLIDES) {
  load.mockResolvedValue(slides);
  const view = render(<PromoCarousel />);
  // 等 fetchPromos 的 promise 結束。
  await act(async () => {});
  return view;
}

describe("PromoCarousel", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    load.mockReset();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("renders nothing when there are no slides or the API fails", async () => {
    const { container } = await renderLoaded([]);
    expect(container.innerHTML).toBe("");

    load.mockRejectedValue(new Error("down"));
    const failed = render(<PromoCarousel />);
    await act(async () => {});
    expect(failed.container.innerHTML).toBe("");
  });

  it("advances to the next slide every five seconds and wraps around", async () => {
    await renderLoaded();
    expect(activeTitle()).toBe("顯示第 1 張：房東免費刊登");

    act(() => vi.advanceTimersByTime(PROMO_INTERVAL_MS));
    expect(activeTitle()).toBe("顯示第 2 張：合作夥伴");

    act(() => vi.advanceTimersByTime(PROMO_INTERVAL_MS * 2));
    expect(activeTitle()).toBe("顯示第 1 張：房東免費刊登");
  });

  it("pauses while hovered and jumps when a dot is clicked", async () => {
    await renderLoaded();
    const region = screen.getByRole("region", { name: "推薦活動" });

    fireEvent.mouseEnter(region);
    act(() => vi.advanceTimersByTime(PROMO_INTERVAL_MS * 3));
    expect(activeTitle()).toBe("顯示第 1 張：房東免費刊登");

    fireEvent.click(screen.getByRole("button", { name: "顯示第 3 張：沒有連結" }));
    expect(activeTitle()).toBe("顯示第 3 張：沒有連結");

    fireEvent.mouseLeave(region);
    act(() => vi.advanceTimersByTime(PROMO_INTERVAL_MS));
    expect(activeTitle()).toBe("顯示第 1 張：房東免費刊登");
  });

  it("links internal paths in place and opens external links in a new tab", async () => {
    await renderLoaded();

    const internal = screen.getByAltText("房東免費刊登").closest("a");
    expect(internal?.getAttribute("href")).toBe("/landlord");
    expect(internal?.getAttribute("target")).toBeNull();

    const external = screen.getByAltText("合作夥伴").closest("a");
    expect(external?.getAttribute("target")).toBe("_blank");
    expect(external?.getAttribute("rel")).toContain("noopener");

    expect(screen.getByAltText("沒有連結").closest("a")).toBeNull();
  });

  it("does not rotate or show dots for a single slide", async () => {
    await renderLoaded([SLIDES[0]]);

    expect(screen.queryByRole("button", { name: /^顯示第/ })).toBeNull();
    expect(screen.getByAltText("房東免費刊登")).toBeTruthy();
  });

  it("shows a text card with title, description and domain when there is no image", async () => {
    await renderLoaded([
      {
        id: 9,
        title: "雙十一特賣",
        image_url: null,
        description: "全館八折",
        link_url: "https://www.partner.example/sale",
      },
    ]);

    expect(screen.queryByRole("img")).toBeNull();
    expect(screen.getByText("雙十一特賣")).toBeTruthy();
    expect(screen.getByText("全館八折")).toBeTruthy();
    expect(screen.getByText(/partner\.example/)).toBeTruthy();
    expect(screen.getByText("雙十一特賣").closest("a")?.getAttribute("href")).toBe(
      "https://www.partner.example/sale"
    );
  });

  it("sizes the frame to the active image's own aspect ratio", async () => {
    await renderLoaded();
    const frame = screen.getByTestId("promo-frame");
    // 圖還沒載入時先用直式 9:16。
    expect(frame.style.getPropertyValue("--promo-ratio")).toBe(String(9 / 16));

    for (const [alt, width, height] of [
      ["房東免費刊登", 1200, 800],
      ["合作夥伴", 1080, 1920],
    ] as const) {
      const image = screen.getByAltText(alt) as HTMLImageElement;
      Object.defineProperty(image, "naturalWidth", { value: width });
      Object.defineProperty(image, "naturalHeight", { value: height });
      fireEvent.load(image);
    }
    expect(frame.style.getPropertyValue("--promo-ratio")).toBe("1.5");

    act(() => vi.advanceTimersByTime(PROMO_INTERVAL_MS));
    expect(frame.style.getPropertyValue("--promo-ratio")).toBe(String(1080 / 1920));
  });

  it("falls back to the domain or a generic label when the title is empty", async () => {
    await renderLoaded([
      { id: 1, title: "", image_url: "http://s3/promo/1.png", description: null, link_url: "https://www.partner.example/x" },
      { id: 2, title: " ", image_url: "http://s3/promo/2.png", description: null, link_url: "/landlord" },
    ]);

    expect(screen.getByAltText("partner.example")).toBeTruthy();
    expect(screen.getByAltText("推薦活動")).toBeTruthy();
    expect(screen.getByRole("button", { name: "顯示第 1 張：partner.example" })).toBeTruthy();
  });
});


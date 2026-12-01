import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Facility, NearbyQuery } from "@/lib/nearby";
import { nearbyNimby } from "@/lib/nimby";
import { ListingNearby } from "./ListingNearby";

const { apiMock } = vi.hoisted(() => ({ apiMock: vi.fn() }));
vi.mock("@/lib/api", () => ({
  api: apiMock,
  NETWORK_ERROR: "無法連線到後端，請確認 API 已啟動且網路可達",
}));

const nimbySites = [
  {
    id: "nimby-hospital-tpe-1", category: "hospital" as const, name: "測試醫院",
    subtype: "醫院", address: "測試路1號", lat: 25.0305, lng: 121.5405,
  },
  {
    id: "nimby-gas_station-1", category: "gas_station" as const, name: "測試加油站",
    subtype: "加油站", address: "測試路2號", lat: 25.031, lng: 121.541,
  },
];

beforeEach(() => {
  apiMock.mockReset();
  apiMock.mockResolvedValue(nimbySites);
});

type MapProps = {
  onStatus: (status: string) => void;
  nimby: { id: string }[];
  onSelectNimby: (id: string | null) => void;
};

vi.mock("@/components/NearbyMap", async () => {
  const { useEffect } = await import("react");
  return {
    NearbyMap: ({ onStatus, nimby, onSelectNimby }: MapProps) => {
      useEffect(() => {
        onStatus("ready");
      }, [onStatus]);
      return (
        <div data-testid="nearby-map" data-nimby={nimby.length}>
          {nimby[0] && (
            <button
              type="button"
              onClick={() => onSelectNimby(nimby[0].id)}
            >
              select-nimby
            </button>
          )}
        </div>
      );
    },
  };
});

function facility(
  id: string,
  name: string,
  distance: number,
  detail?: string
): Facility {
  return {
    id,
    name,
    type: "早餐店",
    detail,
    latitude: 25.031,
    longitude: 121.54,
    distance,
  };
}

const restaurants = [
  facility("a", "好初早餐", 320),
  facility("b", "阜杭豆漿", 480),
];

function renderNearby(
  fetcher: (query: NearbyQuery) => Promise<Facility[]>,
  approximate = false
) {
  return render(
    <ListingNearby
      listingId={7}
      latitude={25.03}
      longitude={121.54}
      approximate={approximate}
      fetcher={fetcher}
    />
  );
}

describe("ListingNearby", () => {
  it("shows a prompt and does not query before a category is tapped", () => {
    const fetcher = vi.fn(async () => restaurants);
    renderNearby(fetcher);

    expect(
      screen.getByText("點選上方分類，查看附近的生活機能。")
    ).toBeTruthy();
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("queries the tapped category and lists the nearest places", async () => {
    const user = userEvent.setup();
    const fetcher = vi.fn(async () => restaurants);
    renderNearby(fetcher);

    await user.click(screen.getByRole("button", { name: "餐廳" }));

    expect(fetcher).toHaveBeenCalledTimes(1);
    expect(fetcher).toHaveBeenCalledWith({
      center: { lat: 25.03, lng: 121.54 },
      radius: 1000,
      category: "restaurant",
    });
    expect(await screen.findByText("好初早餐")).toBeTruthy();
    expect(screen.getByText("最近的餐廳")).toBeTruthy();
    expect(screen.getByText(/共 2 間/)).toBeTruthy();

    const link = screen.getByRole("link", {
      name: "在 Google 地圖開啟 好初早餐",
    });
    expect(link.getAttribute("href")).toContain("query_place_id=a");
    expect(link.getAttribute("target")).toBe("_blank");

    const row = screen.getByRole("button", { name: /好初早餐/ });
    await user.click(row);
    expect(row.getAttribute("aria-pressed")).toBe("true");
  });

  it("queries YouBike and links it on Google Maps by coordinates", async () => {
    const user = userEvent.setup();
    const fetcher = vi.fn(async () => [
      facility("youbike-1", "市政府站", 120, "可借 4 · 可還 6"),
    ]);
    renderNearby(fetcher);

    await user.click(screen.getByRole("button", { name: "YouBike" }));
    expect(screen.queryByRole("button", { name: "重新整理" })).toBeNull();

    expect(fetcher).toHaveBeenCalledWith({
      center: { lat: 25.03, lng: 121.54 },
      radius: 1000,
      category: "youbike",
    });
    expect(await screen.findByText("市政府站")).toBeTruthy();
    expect(screen.getByText(/可借 4 · 可還 6/)).toBeTruthy();
    expect(screen.getByText(/雙北市政府交通局/)).toBeTruthy();

    const link = screen.getByRole("link", {
      name: "在 Google 地圖開啟 市政府站",
    });
    expect(link.getAttribute("href")).toContain("query=25.031%2C121.54");
    expect(link.getAttribute("href")).not.toContain("query_place_id");
  });

  it("keeps the result cached when the same category is tapped again", async () => {
    const user = userEvent.setup();
    const fetcher = vi.fn(async () => restaurants);
    renderNearby(fetcher);

    await user.click(screen.getByRole("button", { name: "餐廳" }));
    await screen.findByText("好初早餐");
    await user.click(screen.getByRole("button", { name: "餐廳" }));

    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it("re-queries with the new radius when a category is active", async () => {
    const user = userEvent.setup();
    const fetcher = vi.fn(async () => restaurants);
    renderNearby(fetcher);

    await user.click(screen.getByRole("button", { name: "餐廳" }));
    await user.click(screen.getByRole("button", { name: "500 公尺" }));

    expect(fetcher).toHaveBeenLastCalledWith({
      center: { lat: 25.03, lng: 121.54 },
      radius: 500,
      category: "restaurant",
    });
    expect(fetcher).toHaveBeenCalledTimes(2);
  });

  it("shows an error with a retry action", async () => {
    const user = userEvent.setup();
    const fetcher = vi
      .fn()
      .mockRejectedValueOnce(new Error("boom"))
      .mockResolvedValueOnce(restaurants);
    renderNearby(fetcher);

    await user.click(screen.getByRole("button", { name: "餐廳" }));
    expect(await screen.findByRole("alert")).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "重新查詢" }));
    expect(await screen.findByText("好初早餐")).toBeTruthy();
    expect(fetcher).toHaveBeenCalledTimes(2);
  });

  it("warns when the listing location is approximate", async () => {
    const user = userEvent.setup();
    renderNearby(vi.fn(async () => restaurants), true);

    expect(
      screen.getByText("位置為推估值，周邊機能僅供參考。")
    ).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "餐廳" }));
    expect(await screen.findByText("好初早餐")).toBeTruthy();
  });

  it("overlays NIMBY sites and opens their card when toggled on", async () => {
    const user = userEvent.setup();
    renderNearby(vi.fn(async () => restaurants));

    const map = screen.getByTestId("nearby-map");
    expect(map.getAttribute("data-nimby")).toBe("0");
    expect(screen.queryByText(/周邊關注設施（/)).toBeNull();

    await user.click(
      screen.getByRole("checkbox", { name: "顯示周邊關注設施" })
    );

    const expected = nearbyNimby({ lat: 25.03, lng: 121.54 }, 1000, nimbySites);
    expect(expected.length).toBeGreaterThan(0);
    await waitFor(() =>
      expect(map.getAttribute("data-nimby")).toBe(String(expected.length))
    );
    expect(screen.getByText(/周邊關注設施（1 公里內）/)).toBeTruthy();
    await waitFor(() =>
      expect(screen.queryByText("載入中…")).toBeNull()
    );

    await user.click(screen.getByRole("button", { name: "select-nimby" }));
    expect(screen.getByText(expected[0].name)).toBeTruthy();

    const link = screen.getByRole("link", { name: /在 Google 地圖開啟/ });
    expect(link.getAttribute("href")).toContain("query=");
    expect(link.getAttribute("href")).not.toContain("query_place_id");

    await user.click(
      screen.getByRole("checkbox", { name: "顯示周邊關注設施" })
    );
    expect(screen.queryByText(expected[0].name)).toBeNull();
  });

  it("expands the map to fullscreen and closes with the button or Escape", async () => {
    const user = userEvent.setup();
    renderNearby(vi.fn(async () => restaurants));

    const root = screen.getByTestId("nearby-root");
    expect(root.className).not.toContain("fixed");

    await user.click(screen.getByRole("button", { name: "放大地圖" }));
    expect(root.className).toContain("fixed");
    expect(document.body.style.overflow).toBe("hidden");
    // 全螢幕時類別、半徑、嫌惡設施仍在最上面。
    expect(screen.getByRole("button", { name: "餐廳" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "500 公尺" })).toBeTruthy();
    expect(
      screen.getByRole("checkbox", { name: "顯示周邊關注設施" })
    ).toBeTruthy();

    await user.click(
      screen.getByRole("button", { name: "關閉全螢幕地圖" })
    );
    expect(root.className).not.toContain("fixed");
    expect(document.body.style.overflow).toBe("");

    await user.click(screen.getByRole("button", { name: "放大地圖" }));
    fireEvent.keyDown(window, { key: "Escape" });
    expect(root.className).not.toContain("fixed");
  });
});

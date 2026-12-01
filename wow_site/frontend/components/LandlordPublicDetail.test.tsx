import { render, screen, within } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { ListingDetail } from "./ListingDetail";
import type { Detail } from "@/lib/types";

const { apiMock, locateMock } = vi.hoisted(() => ({ apiMock: vi.fn(), locateMock: vi.fn() }));
vi.mock("@/lib/google-maps", () => ({ locateListingAddress: locateMock }));
vi.mock("@/lib/api", () => ({ api: apiMock, getCachedUser: () => null }));
vi.mock("@/components/ListingNearby", () => ({ ListingNearby: (props: { latitude: number; longitude: number; approximate: boolean }) => <div data-testid="nearby-map">{JSON.stringify(props)}</div> }));
vi.mock("@/components/ListingGallery", () => ({ ListingGallery: () => null }));
vi.mock("@/components/ListingActions", () => ({
  CompareButton: () => null, CompareLink: () => null, FavoriteButton: () => null, SourceLink: () => <a href="https://591.com.tw">查看 591 原始刊登</a>,
}));

beforeEach(() => {
  vi.stubGlobal("matchMedia", vi.fn(() => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() })));
  apiMock.mockReset();
  locateMock.mockReset().mockResolvedValue(null);
});

function makeLandlordDetail(confirmed: string[] | null, review: string): Detail {
  return {
    id: 100, source: "landlord", review_status: review, title: "房東公開測試", rent: 15000, kind: 2,
    rental_type: "獨立套房", district: "大安區", area_ping: 8, bedrooms: 1, living_rooms: 0,
    bathrooms: 1, floor: 3, total_floor: 5, mrt_distance_m: null, bus_distance_m: null,
    image_url: null, image_count: 0, source_url: "https://591.com.tw/should-not-show", furniture: [], amenities: [],
    preferred_hits: 0, preferred_total: 0, preferred_matched: [], inferred: true, analysis_status: "done",
    description: "房東自填", full_address: "台北市大安區測試路", latitude: null, longitude: null,
    upload_date: "2026-11-02", rental_period: "最短租期12個月", deposit: "30,000 元", management_fee: "500 元／月",
    mrt_station: null, bus_stop: null, radar: null, images: [{ position: 1, url: "/landlord/100/cover.jpg" }], furniture_present: { "衣櫃": true, "浴缸": true },
    furniture_evidence: { "衣櫃": [{ position: 1, confidence: .9 }], "浴缸": [{ position: 1, confidence: .8 }] },
    inference: { model: "yolo26m", image_count: 1, inferred_at: null },
    listing_facilities: ["冰箱"], equipment_facilities: confirmed ?? ["冰箱", "浴缸"], confirmed_facilities: confirmed,
  } as Detail;
}

it.each([
  { confirmed: null, review: "unconfirmed" },
  { confirmed: [], review: "confirmed" },
  { confirmed: ["冷氣", "窗戶"], review: "confirmed" },
  { confirmed: ["冷氣"], review: "stale" },
])("shows landlord equipment with the correct confirmation label (%s)", async ({ confirmed, review }) => {
  const detail = makeLandlordDetail(confirmed, review);
  apiMock.mockImplementation(async (path) => path === "/api/meta"
    ? { districts: [], rental_types: {}, furniture: { bathtub: "浴缸" }, amenities: {} } : detail);
  render(<ListingDetail id="100" />);
  const section = await screen.findByRole("region", { name: "設備與家具" });
  expect(within(section).getByText(review === "confirmed" ? "房東已儲存的確認清單" : review === "stale" ? "先前確認清單（資料已更新，需重新確認）" : "刊登資訊及照片辨識（尚未經房東確認）")).toBeTruthy();
  for (const label of (confirmed ?? detail.listing_facilities!)) expect(within(section).getAllByText(label)[0]).toBeTruthy();
  expect(screen.getByText("房東自行刊登")).toBeTruthy();
  expect(within(section).queryByText("591")).toBeNull();
  const ai = screen.getByRole("region", { name: "AI 家具辨識" });
  expect(within(ai).getByText("浴缸")).toBeTruthy();
  expect(within(ai).queryByText("衣櫃")).toBeNull();
  expect(within(ai).getByText("確認")).toBeTruthy();
  expect(within(ai).getByRole("button", { name: "查看第 1 張照片" })).toBeTruthy();
  expect(within(ai).queryByText(/尚未完成照片辨識/)).toBeNull();
  expect(within(section).getAllByText("浴缸")[0].closest("li")).toBeTruthy();
  expect(within(section).getByRole("link", { name: /查看 AI 辨識證據/ })).toBeTruthy();
  if ((confirmed ?? detail.listing_facilities!).length) {
    expect(within(section).getAllByText("房東提供").length).toBeGreaterThan(0);
  }
  expect(document.body.textContent).not.toContain("591");
  expect(apiMock.mock.calls.every(([, init]) => !init?.method)).toBe(true);
});

it.each([
  { source: "landlord", status: "done", inferred: true, label: null },
  { source: "landlord", status: "pending", inferred: false, label: "家具待辨識" },
  { source: "landlord", status: "failed", inferred: false, label: "家具辨識失敗" },
  { source: "591", status: null, inferred: false, label: "家具未推論" },
 ] as const)("list card keeps the real analysis status ($source/$status)", async ({ source, status, inferred, label }) => {
  const { ListingCard } = await import("./ListingCard");
  const card = { id: 100, title: "測試房源", source, analysis_status: status, inferred,
    image_count: 1, image_url: null, rent: 15000, district: "大安區", kind: 2,
    rental_type: "獨立套房", area_ping: 8, floor: 3, total_floor: 5,
    bedrooms: 1, living_rooms: 0, bathrooms: 1, mrt_distance_m: null, source_url: null,
    furniture: [], amenities: [], preferred_matched: [], preferred_hits: 0, preferred_total: 0,
  } as import("@/lib/types").Card;
  render(<ListingCard card={card} furniture={{}} />);
  if (label) expect(screen.getByText(label)).toBeTruthy();
  else expect(screen.queryByText(/家具未推論|家具待辨識|家具辨識失敗/)).toBeNull();
});

it.each([
  { source: "landlord", latitude: null, longitude: null, lookup: true },
  { source: "landlord", latitude: 25.03, longitude: 121.54, lookup: false },
  { source: "591", latitude: 25.03, longitude: 121.54, lookup: false },
])("uses the existing nearby map with real coordinates ($source/$lookup)", async ({ source, latitude, longitude, lookup }) => {
  const detail = { ...makeLandlordDetail(null, "unconfirmed"), source, latitude, longitude } as Detail;
  locateMock.mockResolvedValue({ latitude: 25.04, longitude: 121.55, approximate: true });
  apiMock.mockImplementation(async (path) => path === "/api/meta"
    ? { districts: [], rental_types: {}, furniture: {}, amenities: {} } : detail);
  render(<ListingDetail id="100" />);
  const map = await screen.findByTestId("nearby-map");
  const props = JSON.parse(map.textContent!);
  expect(props.latitude).toBe(lookup ? 25.04 : latitude);
  expect(props.longitude).toBe(lookup ? 121.55 : longitude);
  expect(props.approximate).toBe(lookup);
  expect(locateMock.mock.calls.length).toBe(lookup ? 1 : 0);
});

it("keeps the address link when geocoding fails instead of inventing a location", async () => {
  const detail = makeLandlordDetail(null, "unconfirmed");
  apiMock.mockImplementation(async (path) => path === "/api/meta"
    ? { districts: [], rental_types: {}, furniture: {}, amenities: {} } : detail);
  render(<ListingDetail id="100" />);
  expect(await screen.findByRole("link", { name: "在 Google 地圖查看位置" })).toBeTruthy();
  expect(screen.queryByTestId("nearby-map")).toBeNull();
});

it.each([null, { name: "測試屋主", phone: "0912345678", role: "agent" as const, hours: null },
  { name: "測試屋主", phone: "0912345678", role: "landlord" as const, hours: "晚上六點後" }])("shows only opted-in landlord contact (%s)", async (contact) => {
  const detail = { ...makeLandlordDetail(null, "unconfirmed"), landlord_contact: contact };
  apiMock.mockImplementation(async (path) => path === "/api/meta"
    ? { districts: [], amenities: {}, furniture: {}, rental_types: {} } : detail);
  render(<ListingDetail id="100" />);
  await screen.findByRole("heading", { name: "房屋描述與屋主聯絡資訊" });
  if (contact) {
    expect(screen.getByRole("heading", { name: "屋主聯絡方式" })).toBeTruthy();
    expect(screen.getByText("測試屋主")).toBeTruthy();
    expect(screen.getByRole("link", { name: "0912345678" }).getAttribute("href")).toBe("tel:0912345678");
    expect(screen.getByText(contact.role === "agent" ? "代理人" : "房東本人")).toBeTruthy();
    if (contact.hours) expect(screen.getByText(contact.hours)).toBeTruthy();
    else expect(screen.queryByText("方便聯絡時間")).toBeNull();
  } else {
    expect(screen.queryByRole("heading", { name: "屋主聯絡方式" })).toBeNull();
    expect(screen.queryByRole("link", { name: "0912345678" })).toBeNull();
  }
  expect(screen.queryByRole("link", { name: "查看 591 原始刊登" })).toBeNull();
});

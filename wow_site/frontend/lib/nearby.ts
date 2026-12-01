import { importLibrary } from "@googlemaps/js-api-loader";
import { ensureGoogleMaps } from "@/lib/google-maps";

export type NearbyCategoryKey =
  | "restaurant"
  | "gym"
  | "hospital"
  | "convenience_store"
  | "supermarket"
  | "department_store"
  | "youbike";

/** 走 Google Places Nearby Search 的分類；YouBike 另外接市府開放資料。 */
export type PlacesCategoryKey = Exclude<NearbyCategoryKey, "youbike">;

export type NearbyCategory = {
  key: NearbyCategoryKey;
  label: string;
  /** Places API 的 includedTypes。 */
  type: string;
  /** 24×24 線性圖示；tabs、清單與地圖標記共用同一組 path。 */
  paths: string[];
};

export type LatLng = { lat: number; lng: number };

export type NearbyQuery = {
  center: LatLng;
  radius: number;
  category: NearbyCategoryKey;
  /** 手動重新整理時繞過 60 秒的模組快取。 */
  force?: boolean;
};

export type NearbyPlacesQuery = {
  center: LatLng;
  radius: number;
  category: PlacesCategoryKey;
};

/** 一筆設施；distance 為與房源的直線距離（公尺）。 */
export type Facility = {
  id: string;
  name: string;
  type: string | null;
  /** 額外資訊（例如 YouBike 的可借／可還數量）。 */
  detail?: string;
  latitude: number;
  longitude: number;
  distance: number;
  /** YouBike 站點資料的來源更新時間（ISO）。 */
  updatedAt?: string;
};

export const NEARBY_RADII = [500, 1000, 2000] as const;
export const DEFAULT_NEARBY_RADIUS = 1000;
export const NEARBY_RESULT_LIMIT = 5;

// 只取功能需要的欄位。這組已是目前最低的 Nearby Search Pro 級距；
// 不碰 rating、營業時間、評論、照片等高階計費欄位。
export const NEARBY_FIELDS = [
  "id",
  "displayName",
  "location",
  "primaryTypeDisplayName",
] as const;

export const FACILITY_CATEGORIES: NearbyCategory[] = [
  {
    key: "restaurant",
    label: "餐廳",
    type: "restaurant",
    paths: [
      "M6 3v7a2 2 0 0 0 4 0V3",
      "M8 3v18",
      "M16 3c-1.2 1.4-2 3.2-2 5.5 0 1.5.7 2.5 2 2.5V21",
    ],
  },
  {
    key: "gym",
    label: "健身房",
    type: "gym",
    paths: ["M4 9v6", "M7 7v10", "M17 7v10", "M20 9v6", "M7 12h10"],
  },
  {
    key: "hospital",
    label: "醫院",
    type: "hospital",
    paths: ["M4 4h16v16H4z", "M12 8v8", "M8 12h8"],
  },
  {
    key: "convenience_store",
    label: "便利商店",
    type: "convenience_store",
    paths: ["M4 10v10h16V10", "M3 4h18l-1 6H4L3 4z", "M10 20v-5h4v5"],
  },
  {
    key: "supermarket",
    label: "超市",
    type: "supermarket",
    paths: [
      "M3 4h2l2.4 11.2a2 2 0 0 0 2 1.6h7.7a2 2 0 0 0 2-1.6L21 8H6",
      "M10 21h.01M18 21h.01",
    ],
  },
  {
    key: "department_store",
    label: "百貨公司",
    type: "department_store",
    paths: ["M5 8h14l-1 12H6L5 8z", "M9 8V6a3 3 0 0 1 6 0v2"],
  },
  {
    key: "youbike",
    label: "YouBike",
    type: "youbike",
    paths: [
      "M5.5 17.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Z",
      "M18.5 17.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Z",
      "M8 12h5l3-4",
      "M12 17.5 15 12",
      "M15 7h3",
    ],
  },
];

export function categoryOf(key: NearbyCategoryKey | null): NearbyCategory | null {
  return FACILITY_CATEGORIES.find((item) => item.key === key) ?? null;
}

export function radiusLabel(radius: number): string {
  return radius >= 1000 ? `${radius / 1000} 公里` : `${radius} 公尺`;
}

/** 兩點直線距離（公尺）；不呼叫 Google Routes API。 */
export function haversineMeters(from: LatLng, to: LatLng): number {
  const earthRadius = 6371000;
  const toRad = (value: number) => (value * Math.PI) / 180;
  const dLat = toRad(to.lat - from.lat);
  const dLng = toRad(to.lng - from.lng);
  const lat1 = toRad(from.lat);
  const lat2 = toRad(to.lat);
  const h =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLng / 2) ** 2;
  return 2 * earthRadius * Math.asin(Math.sqrt(h));
}

/** 只把需要的欄位放進 request；半徑、排序與筆數都在這裡固定。 */
export function buildNearbyRequest({
  center,
  radius,
  category,
}: NearbyPlacesQuery) {
  const config = categoryOf(category);
  return {
    fields: [...NEARBY_FIELDS],
    locationRestriction: { center, radius },
    includedTypes: [config?.type ?? category],
    maxResultCount: NEARBY_RESULT_LIMIT,
    rankPreference: "DISTANCE" as const,
    language: "zh-TW",
    region: "TW",
  };
}

type NearbyPlace = {
  id?: string | null;
  displayName?: string | null;
  location?: { lat: () => number; lng: () => number } | null;
  primaryTypeDisplayName?: string | null;
};

/** 計算距離、由近到遠排序，只留最近的 5 筆；沒有座標的設施直接略過。 */
export function toFacilities(
  places: NearbyPlace[],
  center: LatLng
): Facility[] {
  return places
    .flatMap((place) => {
      const location = place.location;
      if (!location) return [];
      const point = { lat: location.lat(), lng: location.lng() };
      return [
        {
          id: place.id ?? `${point.lat},${point.lng}`,
          name: place.displayName?.trim() || "未命名設施",
          type: place.primaryTypeDisplayName?.trim() || null,
          latitude: point.lat,
          longitude: point.lng,
          distance: Math.round(haversineMeters(center, point)),
        },
      ];
    })
    .sort((a, b) => a.distance - b.distance)
    .slice(0, NEARBY_RESULT_LIMIT);
}

const YOUBIKE_FEED_URL = "/api/youbike";
// 站點與車位約每分鐘更新一次；同一次瀏覽內不重抓整份 feed。
const YOUBIKE_TTL_MS = 60_000;

type YouBikeRow = {
  act?: string;
  sna?: string;
  sno?: string;
  latitude?: number | string;
  longitude?: number | string;
  available_rent_bikes?: number | string;
  available_return_bikes?: number | string;
  srcUpdateTime?: string;
};

type YouBikeStation = {
  id: string;
  name: string;
  latitude: number;
  longitude: number;
  rent: number;
  ret: number;
};

let youbikeCache: {
  at: number;
  stations: YouBikeStation[];
  updatedAt?: string;
} | null = null;

function latestUpdate(rows: YouBikeRow[]): string | undefined {
  const times = rows
    .map((row) => row.srcUpdateTime)
    .filter((value): value is string => Boolean(value))
    .sort((a, b) => Date.parse(b) - Date.parse(a));
  return times[0];
}

async function loadYouBikeStations(force = false): Promise<{
  stations: YouBikeStation[];
  updatedAt?: string;
}> {
  if (!force && youbikeCache && Date.now() - youbikeCache.at < YOUBIKE_TTL_MS) {
    return youbikeCache;
  }
  const response = await fetch(YOUBIKE_FEED_URL, { cache: "no-store" });
  if (!response.ok) {
    throw new Error(`YouBike feed ${response.status}`);
  }
  const rows = (await response.json()) as YouBikeRow[];
  const stations = rows.flatMap((row) => {
    if (String(row.act ?? "") !== "1") return [];
    const latitude = Number(row.latitude);
    const longitude = Number(row.longitude);
    if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) return [];
    const rawName = String(row.sna ?? "").trim();
    return [
      {
        id: `youbike-${row.sno ?? `${latitude},${longitude}`}`,
        name: rawName.replace(/^YouBike2\.0E?_/, "") || rawName || "YouBike 站點",
        latitude,
        longitude,
        rent: Number(row.available_rent_bikes) || 0,
        ret: Number(row.available_return_bikes) || 0,
      },
    ];
  });
  youbikeCache = { at: Date.now(), stations, updatedAt: latestUpdate(rows) };
  return youbikeCache;
}

/** 台北市 YouBike 2.0 即時站點；不呼叫 Google Places。 */
export async function searchYouBikeStations(
  query: NearbyQuery,
  options: { force?: boolean } = {}
): Promise<Facility[]> {
  const { stations, updatedAt } = await loadYouBikeStations(options.force);
  return stations
    .map((station) => ({
      station,
      distance: haversineMeters(query.center, {
        lat: station.latitude,
        lng: station.longitude,
      }),
    }))
    .filter(({ distance }) => distance <= query.radius)
    .sort((a, b) => a.distance - b.distance)
    .slice(0, NEARBY_RESULT_LIMIT)
    .map(({ station, distance }) => ({
      id: station.id,
      name: station.name,
      type: "YouBike",
      detail: `可借 ${station.rent} · 可還 ${station.ret}`,
      latitude: station.latitude,
      longitude: station.longitude,
      distance: Math.round(distance),
      updatedAt,
    }));
}

/**
 * 開啟該設施的 Google Maps 頁面（Maps URLs，免費、不需 API key）。
 * Places 設施用 Place ID；YouBike 沒有 Place ID，改用座標。
 */
export function googleMapsPlaceUrl(facility: Facility): string {
  const base = "https://www.google.com/maps/search/?api=1";
  const tag = "utm_source=wow_site&utm_campaign=place_details_search";
  const hasPlaceId =
    !facility.id.startsWith("youbike-") &&
    !facility.id.startsWith("nimby-") &&
    !facility.id.includes(",");
  const query = hasPlaceId
    ? `${encodeURIComponent(facility.name)}&query_place_id=${encodeURIComponent(facility.id)}`
    : encodeURIComponent(`${facility.latitude},${facility.longitude}`);
  return `${base}&query=${query}&${tag}`;
}

/** 查詢目前分類最近的 5 家設施；只在使用者主動切換分類或半徑時呼叫。 */
export async function searchNearbyFacilities(
  query: NearbyQuery
): Promise<Facility[]> {
  if (query.category === "youbike") {
    return searchYouBikeStations(query, { force: query.force });
  }
  ensureGoogleMaps();
  const { Place } = await importLibrary("places");
  const { places } = await Place.searchNearby(
    buildNearbyRequest({
      center: query.center,
      radius: query.radius,
      category: query.category,
    })
  );
  return toFacilities(places, query.center);
}

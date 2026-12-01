import { api } from "@/lib/api";
import { haversineMeters, type Facility, type LatLng } from "@/lib/nearby";

export type NimbyCategoryKey =
  | "gas_station"
  | "funeral"
  | "incinerator"
  | "waste"
  | "fire_station"
  | "religion"
  | "hospital";

export type NimbySite = {
  id: string;
  category: NimbyCategoryKey;
  name: string;
  subtype: string;
  address: string;
  lat: number;
  lng: number;
};

export type NimbyCategory = {
  key: NimbyCategoryKey;
  label: string;
  /** 24×24 線性圖示。 */
  paths: string[];
};

export type NearbyNimby = Facility & { category: NimbyCategoryKey };

export const NIMBY_CATEGORIES: NimbyCategory[] = [
  {
    key: "gas_station",
    label: "加油站/加氣站",
    paths: [
      "M4 20V6a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v14",
      "M4 20h12",
      "M8 10h4",
      "M14 8h3l2 2v8a2 2 0 0 1-4 0v-4h-1",
    ],
  },
  {
    key: "funeral",
    label: "殯葬設施",
    paths: [
      "M9 10h6v10H9z",
      "M12 10V7",
      "M12 7c1.2-1.2 1.2-2.8 0-4-1.2 1.2-1.2 2.8 0 4Z",
      "M7 20h10",
    ],
  },
  {
    key: "incinerator",
    label: "焚化廠",
    paths: [
      "M3 21h18",
      "M4 21V11l5 3v-3l5 3V8l6 3v10",
      "M8 17h.01",
      "M12 17h.01",
      "M16 17h.01",
    ],
  },
  {
    key: "waste",
    label: "廢棄物處理場",
    paths: [
      "M4 7h16",
      "M9 7V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2",
      "M6 7l1 13h10l1-13",
      "M10 11v6",
      "M14 11v6",
    ],
  },
  {
    key: "fire_station",
    label: "消防分隊",
    paths: [
      "M9 8h6",
      "M12 4v4",
      "M7 10h10v10H7z",
      "M9 10V8a3 3 0 0 1 6 0v2",
      "M9 15h6",
    ],
  },
  {
    key: "religion",
    label: "宗教團體",
    paths: [
      "M3 21h18",
      "M5 21V11h14v10",
      "M2 11l10-6 10 6",
      "M9 21v-6h6v6",
    ],
  },
  {
    key: "hospital",
    label: "醫院",
    paths: [
      "M4 21V6h16v15",
      "M3 21h18",
      "M9 21v-5h6v5",
      "M12 9v4",
      "M10 11h4",
    ],
  },
];

export function nimbyCategoryOf(key: NimbyCategoryKey): NimbyCategory {
  return (
    NIMBY_CATEGORIES.find((item) => item.key === key) ?? NIMBY_CATEGORIES[0]
  );
}

let sitesPromise: Promise<NimbySite[]> | null = null;

/** 第一次打開圖層才抓；失敗後下次再試，成功後全站共用同一份。 */
export function loadNimbySites(): Promise<NimbySite[]> {
  if (!sitesPromise) {
    sitesPromise = api<NimbySite[]>("/api/nimby").catch((error) => {
      sitesPromise = null;
      throw error;
    });
  }
  return sitesPromise;
}

/** 目前半徑內的嫌惡設施，依直線距離由近到遠。 */
export function nearbyNimby(
  center: LatLng,
  radius: number,
  sites: NimbySite[]
): NearbyNimby[] {
  return sites
    .map((site) => ({
      site,
      distance: haversineMeters(center, { lat: site.lat, lng: site.lng }),
    }))
    .filter(({ distance }) => distance <= radius)
    .sort((a, b) => a.distance - b.distance)
    .map(({ site, distance }) => ({
      id: site.id,
      category: site.category,
      name: site.name,
      type: nimbyCategoryOf(site.category).label,
      detail: site.subtype,
      latitude: site.lat,
      longitude: site.lng,
      distance: Math.round(distance),
    }));
}

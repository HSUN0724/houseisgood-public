import type { Detail, Meta } from "./types";

export type FeatureStatus =
  | "listed"
  | "detected"
  | "unlisted"
  | "no_evidence"
  | "not_analyzed";

export type FeatureSource = "listing" | "photo";

export type FeatureItem = {
  key: string;
  name: string;
  source: FeatureSource;
  listingLabel?: string;
  status: FeatureStatus;
  evidence: { position: number; confidence: number }[];
};

export type FeatureGroupKey = "features" | "rules";

export type FeatureGroup = {
  key: FeatureGroupKey;
  label: string;
  items: FeatureItem[];
};

const GROUP_ORDER: { key: FeatureGroupKey; label: string }[] = [
  { key: "features", label: "設備與家具" },
  { key: "rules", label: "租屋限制" },
];

// 只有租屋限制另外分組；其餘 591 標示與照片辨識的項目全部列在同一張清單。
const GROUP_BY_NAME: Record<string, FeatureGroupKey> = {
  可開伙: "rules",
  可養寵物: "rules",
};

export function formatDistance(value: number | null): string {
  if (value === null || !Number.isFinite(value) || value < 0) return "尚未提供";
  return `${Math.round(value).toLocaleString("zh-TW")} 公尺`;
}

export function formatFloor(
  floor: number | null,
  total: number | null
): string {
  if (floor === null || !Number.isFinite(floor)) return "尚未提供";
  if (total === null || !Number.isFinite(total) || total <= 0) {
    return `${floor} 樓`;
  }
  return `${floor}/${total} 樓`;
}

export function perPingRent(
  rent: number | null,
  area: number | null
): number | null {
  if (rent === null || !Number.isFinite(rent) || rent <= 0) return null;
  if (area === null || !Number.isFinite(area) || area <= 0) return null;
  return Math.round(rent / area);
}

export function isFeatureVisible(item: FeatureItem): boolean {
  return item.status === "listed" || item.status === "detected";
}

export function buildFeatureGroups(
  detail: Detail,
  meta: Meta | null
): FeatureGroup[] {
  const buckets = new Map<FeatureGroupKey, FeatureItem[]>(
    GROUP_ORDER.map(({ key }) => [key, []])
  );

  function add(item: FeatureItem) {
    const group = GROUP_BY_NAME[item.name] ?? "features";
    buckets.get(group)?.push(item);
  }

  if (detail.source === "landlord") {
    for (const name of new Set([...(detail.confirmed_facilities ?? detail.listing_facilities ?? []),
      ...detail.amenities.filter((name) => GROUP_BY_NAME[name] === "rules")])) {
      add({ key: `listing:${name}`, name, source: "listing", listingLabel: "房東提供",
        status: "listed", evidence: [] });
    }
  } else {
    const listed = new Set(detail.amenities);
    if (meta) {
      for (const name of Object.values(meta.amenities)) {
        add({
          key: `listing:${name}`,
          name,
          source: "listing",
          status: listed.has(name) ? "listed" : "unlisted",
          evidence: [],
        });
      }
    } else {
      for (const name of detail.amenities) {
        add({
          key: `listing:${name}`,
          name,
          source: "listing",
          status: "listed",
          evidence: [],
        });
      }
    }
  }

  if (meta) {
    for (const [label, name] of Object.entries(meta.furniture)) {
      // 房東 YOLO 原生中文名稱轉為同一份 meta 分類；不把所有原始類別直接列出。
      const evidenceKey = detail.source === "landlord" ? (name === "爐子" ? "瓦斯爐" : name) : label;
      const evidence = detail.inferred
        ? [...(detail.furniture_evidence?.[evidenceKey] ?? [])]
            .filter((entry) => entry.position > 0)
            .sort((left, right) => right.confidence - left.confidence)
        : [];
      const detected =
        detail.inferred &&
        (evidence.length > 0 || detail.furniture_present[evidenceKey] === true);
      add({
        key: `photo:${label}`,
        name,
        source: "photo",
        status: !detail.inferred
          ? "not_analyzed"
          : detected
            ? "detected"
            : "no_evidence",
        evidence,
      });
    }
  }

  return GROUP_ORDER.map(({ key, label }) => ({
    key,
    label,
    items: buckets.get(key) ?? [],
  })).filter((group) => group.items.length > 0);
}

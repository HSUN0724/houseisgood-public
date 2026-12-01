import type { Card } from "@/lib/types";

export type FeatureState = "yes" | "no" | "unknown" | "review";

export type Cell = {
  text: string;
  raw: string;
  state?: FeatureState;
  source?: string;
};

export type CompareRow = {
  key: string;
  label: string;
  cell: (item: Card) => Cell;
  numeric?: (item: Card) => number | null;
  best?: "min" | "max";
  sameTypeOnly?: boolean;
};

export type CompareSection = {
  key: string;
  label: string;
  rows: CompareRow[];
  note?: string;
};

export const MAX_AREA_PING = 500;
export const MAX_MRT_DISTANCE_M = 5000;

const UNKNOWN: Cell = { text: "未知", raw: "unknown", state: "unknown" };

const EMPTY_AMENITY_KEYS = new Set(["cooking_allowed", "pet_allowed"]);
const AMENITY_ORDER = ["冷氣", "冰箱", "洗衣機", "電視", "衣櫃", "床", "沙發"];

function formatNumber(value: number): string {
  return value.toLocaleString("zh-TW");
}

export function validRent(item: Card): number | null {
  return Number.isFinite(item.rent) && item.rent > 0 ? item.rent : null;
}

export function validArea(item: Card): number | null {
  const area = item.area_ping;
  return area !== null && Number.isFinite(area) && area > 0 && area <= MAX_AREA_PING
    ? area
    : null;
}

export function validMrt(item: Card): number | null {
  const distance = item.mrt_distance_m;
  return distance !== null &&
    Number.isFinite(distance) &&
    distance >= 0 &&
    distance <= MAX_MRT_DISTANCE_M
    ? distance
    : null;
}

export function houseLabel(item: Card, items: Card[]): string {
  const title = item.title?.trim();
  if (!title) {
    return `${item.district || "未知行政區"}・${item.rental_type ?? "類型未知"}・$${formatNumber(item.rent)}`;
  }
  const duplicated = items.filter((other) => other.title?.trim() === title).length > 1;
  return duplicated ? `${title}（${item.district}）` : title;
}

export function hasMixedRentalTypes(items: Card[]): boolean {
  return new Set(items.map((item) => item.rental_type ?? "未知")).size > 1;
}

export function buildSections(
  items: Card[],
  furniture: Record<string, string>,
  amenities: Record<string, string>
): CompareSection[] {
  const basic: CompareRow[] = [
    {
      key: "rent",
      label: "月租",
      cell: (item) => {
        const rent = validRent(item);
        return rent === null
          ? UNKNOWN
          : { text: `${formatNumber(rent)} 元`, raw: String(rent) };
      },
      numeric: validRent,
      best: "min",
    },
    {
      key: "area",
      label: "坪數",
      cell: (item) => {
        const area = validArea(item);
        return area === null ? UNKNOWN : { text: `${area} 坪`, raw: String(area) };
      },
      numeric: validArea,
    },
    {
      key: "per_ping",
      label: "每坪租金",
      cell: (item) => {
        const perPing = perPingRent(item);
        return perPing === null
          ? UNKNOWN
          : { text: `${formatNumber(perPing)} 元`, raw: String(perPing) };
      },
      numeric: perPingRent,
      best: "min",
      sameTypeOnly: true,
    },
    {
      key: "district",
      label: "行政區",
      cell: (item) => {
        const district = item.district?.trim();
        return district ? { text: district, raw: district } : UNKNOWN;
      },
    },
    {
      key: "rental_type",
      label: "房屋類型",
      cell: (item) =>
        item.rental_type
          ? { text: item.rental_type, raw: item.rental_type }
          : UNKNOWN,
    },
    {
      key: "rooms",
      label: "房／廳／衛",
      cell: (item) => {
        if (
          item.bedrooms === null &&
          item.living_rooms === null &&
          item.bathrooms === null
        ) {
          return UNKNOWN;
        }
        const value = [item.bedrooms, item.living_rooms, item.bathrooms]
          .map((room) => room ?? "?")
          .join("/");
        return { text: value, raw: value };
      },
    },
    {
      key: "floor",
      label: "樓層",
      cell: (item) => {
        if (item.floor === null) return UNKNOWN;
        const value = `${item.floor}/${item.total_floor ?? "?"} 樓`;
        return { text: value, raw: value };
      },
    },
  ];

  const transit: CompareRow[] = [
    {
      key: "mrt",
      label: "最近捷運距離",
      cell: (item) => {
        const distance = validMrt(item);
        return distance === null
          ? UNKNOWN
          : { text: `${formatNumber(distance)} 公尺`, raw: String(distance) };
      },
    },
  ];

  const amenityRows: CompareRow[] = Object.entries(amenities)
    .filter(([key]) => !EMPTY_AMENITY_KEYS.has(key))
    .sort(
      ([, left], [, right]) =>
        orderOf(AMENITY_ORDER, left) - orderOf(AMENITY_ORDER, right)
    )
    .map(([, name]) => ({
      key: `amenity_${name}`,
      label: name,
      cell: (item) => amenityCell(item, name),
    }));

  const furnitureRows: CompareRow[] = Object.entries(furniture).map(
    ([label, name]) => ({
      key: `furniture_${label}`,
      label: name,
      cell: (item) => furnitureCell(item, label),
    })
  );

  const ruleRows: CompareRow[] = Object.entries(amenities)
    .filter(([key]) => EMPTY_AMENITY_KEYS.has(key))
    .map(([, name]) => ({
      key: `rule_${name}`,
      label: name,
      cell: (item) => amenityCell(item, name),
    }));

  const sections: CompareSection[] = [
    { key: "basic", label: "基本資訊", rows: basic },
    { key: "transit", label: "交通與位置", rows: transit },
  ];
  if (amenityRows.length > 0) {
    sections.push({
      key: "amenities",
      label: "家具與設備",
      rows: amenityRows,
      note: "依 591 刊登設備欄位；未列出代表刊登未標示。",
    });
  }
  if (furnitureRows.length > 0) {
    sections.push({
      key: "furniture",
      label: "衛浴與廚房",
      rows: furnitureRows,
      note: "AI 影像辨識結果可能有誤，僅供參考，請以實際屋況為準。",
    });
  }
  if (ruleRows.length > 0) {
    sections.push({
      key: "rules",
      label: "租屋規定",
      rows: ruleRows,
      note: "依 591 刊登標示；未列出代表未標示。",
    });
  }
  return sections;
}

export function rowDiffers(items: Card[], row: CompareRow): boolean {
  return new Set(items.map((item) => row.cell(item).raw)).size > 1;
}

export type SummaryMetric = {
  key: "rent" | "area" | "mrt";
  label: string;
  value: number | null;
  winners: Card[];
  missing: number;
};

export function buildSummary(items: Card[]): SummaryMetric[] {
  return [
    pick(items, "rent", "最低月租", validRent, "min"),
    pick(items, "area", "最大坪數", validArea, "max"),
    pick(items, "mrt", "最近捷運距離", validMrt, "min"),
  ];
}

export function formatMetric(key: SummaryMetric["key"], value: number | null): string {
  if (value === null) return "資料不足";
  if (key === "rent") return `${formatNumber(value)} 元`;
  if (key === "area") return `${value} 坪`;
  return `${formatNumber(value)} 公尺`;
}

function perPingRent(item: Card): number | null {
  const area = validArea(item);
  const rent = validRent(item);
  return area !== null && rent !== null ? Math.round(rent / area) : null;
}

function amenityCell(item: Card, name: string): Cell {
  return item.amenities.includes(name)
    ? { text: "有", raw: "yes", state: "yes", source: "591 刊登標示" }
    : {
        text: "未知",
        raw: "unknown",
        state: "unknown",
        source: "591 刊登未標示",
      };
}

function furnitureCell(item: Card, label: string): Cell {
  if (!item.inferred) {
    return { ...UNKNOWN, source: "尚未完成影像推論" };
  }
  return item.furniture.includes(label)
    ? {
        text: "確認",
        raw: "review",
        state: "review",
        source: "影像分析（未人工確認）",
      }
    : {
        text: "未知",
        raw: "unknown",
        state: "unknown",
        source: "影像未偵測到（不代表沒有）",
      };
}

function orderOf(labels: string[], value: string): number {
  const index = labels.indexOf(value);
  return index === -1 ? labels.length : index;
}

function pick(
  items: Card[],
  key: SummaryMetric["key"],
  label: string,
  read: (item: Card) => number | null,
  direction: "min" | "max"
): SummaryMetric {
  const valid = items
    .map((item) => ({ item, value: read(item) }))
    .filter((entry): entry is { item: Card; value: number } => entry.value !== null);
  if (valid.length === 0) {
    return { key, label, value: null, winners: [], missing: items.length };
  }
  const target =
    direction === "min"
      ? Math.min(...valid.map((entry) => entry.value))
      : Math.max(...valid.map((entry) => entry.value));
  return {
    key,
    label,
    value: target,
    winners: valid
      .filter((entry) => entry.value === target)
      .map((entry) => entry.item),
    missing: items.length - valid.length,
  };
}

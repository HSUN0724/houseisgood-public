import { validArea, validMrt } from "@/lib/compare-model";
import type {
  DimensionKey,
  Meta,
  PersonalItem,
  SavedCriteria,
} from "@/lib/types";

export type Weights = Record<DimensionKey, number>;

export const DEFAULT_WEIGHTS: Weights = {
  traffic: 50,
  equipment: 50,
  space: 50,
  rent_burden: 50,
};

export const DIMENSIONS: {
  key: DimensionKey;
  label: string;
  hint: string;
}[] = [
  {
    key: "traffic",
    label: "交通便利",
    hint: "捷運距離越近越好（同類百分位）",
  },
  {
    key: "equipment",
    label: "設備完善",
    hint: "591 設備項目數（同類百分位）",
  },
  {
    key: "space",
    label: "居住空間",
    hint: "坪數（同類百分位）",
  },
  {
    key: "rent_burden",
    label: "租金負擔",
    hint: "離租金上限越遠，預算餘裕越高",
  },
];

const DIMENSION_KEYS = DIMENSIONS.map((dimension) => dimension.key);
const WEIGHTS_KEY = "compare_weights";
const CRITERIA_KEY = "compare_criteria";

export function formatNumber(value: number): string {
  return value.toLocaleString("zh-TW");
}

function formatArea(value: number): string {
  return value.toLocaleString("zh-TW", { maximumFractionDigits: 1 });
}

export function saveWeights(weights: Weights): void {
  if (typeof window === "undefined") return;
  localStorage.setItem(WEIGHTS_KEY, JSON.stringify(weights));
}

export function loadWeights(): Weights {
  if (typeof window === "undefined") return { ...DEFAULT_WEIGHTS };
  try {
    const stored = JSON.parse(
      localStorage.getItem(WEIGHTS_KEY) ?? "{}"
    ) as Partial<Record<DimensionKey, unknown>>;
    const weights = { ...DEFAULT_WEIGHTS };
    for (const key of DIMENSION_KEYS) {
      const value = stored[key];
      if (typeof value === "number" && Number.isFinite(value)) {
        weights[key] = Math.min(100, Math.max(0, value));
      }
    }
    return weights;
  } catch {
    return { ...DEFAULT_WEIGHTS };
  }
}

export function saveCompareCriteria(criteria: SavedCriteria): void {
  if (typeof window === "undefined") return;
  const saved: SavedCriteria = {
    rent_min: criteria.rent_min,
    rent_max: criteria.rent_max,
    rental_types: criteria.rental_types,
    districts: criteria.districts,
    bedrooms: criteria.bedrooms,
    living_rooms: criteria.living_rooms,
    bathrooms: criteria.bathrooms,
    area_min: criteria.area_min,
    area_max: criteria.area_max,
    furniture: criteria.furniture,
    amenities: criteria.amenities,
  };
  localStorage.setItem(CRITERIA_KEY, JSON.stringify(saved));
}

export function loadCompareCriteria(): SavedCriteria | null {
  if (typeof window === "undefined") return null;
  try {
    const stored = JSON.parse(localStorage.getItem(CRITERIA_KEY) ?? "null") as
      | Partial<SavedCriteria>
      | null;
    if (
      !stored ||
      !Array.isArray(stored.rental_types) ||
      !Array.isArray(stored.districts) ||
      !Array.isArray(stored.furniture) ||
      !Array.isArray(stored.amenities)
    ) {
      return null;
    }
    // 舊版只存過 rent_max，缺少 rent_min 時視為不限。
    return {
      ...stored,
      rent_min: typeof stored.rent_min === "number" ? stored.rent_min : null,
    } as SavedCriteria;
  } catch {
    return null;
  }
}

export function clearCompareCriteria(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem(CRITERIA_KEY);
}

export function criteriaBudget(criteria: SavedCriteria | null): number | null {
  return criteria?.rent_max && criteria.rent_max > 0
    ? criteria.rent_max
    : null;
}

export function criteriaChips(
  criteria: SavedCriteria | null,
  meta: Meta | null
): string[] {
  if (!criteria) return [];
  const chips: string[] = [];
  if (criteria.rent_min !== null && criteria.rent_max !== null) {
    chips.push(
      `租金 ${formatNumber(criteria.rent_min)}–${formatNumber(criteria.rent_max)} 元`
    );
  } else if (criteria.rent_min !== null) {
    chips.push(`租金 ≥ ${formatNumber(criteria.rent_min)} 元`);
  } else if (criteria.rent_max !== null && criteria.rent_max > 0) {
    chips.push(`租金 ≤ ${formatNumber(criteria.rent_max)} 元`);
  }

  const types = criteria.rental_types ?? [];
  if (types.length > 0 && types.length < 4) {
    chips.push(
      "類型：" +
        types
          .map((kind) => meta?.rental_types[String(kind)] ?? String(kind))
          .join("、")
    );
  }

  if (criteria.districts?.length) {
    chips.push(`行政區：${criteria.districts.join("、")}`);
  }

  const rooms: string[] = [];
  if (criteria.bedrooms !== null) rooms.push(`${criteria.bedrooms}房`);
  if (criteria.living_rooms !== null) rooms.push(`${criteria.living_rooms}廳`);
  if (criteria.bathrooms !== null) rooms.push(`${criteria.bathrooms}衛`);
  if (rooms.length > 0) chips.push(`格局：${rooms.join("")}`);

  if (criteria.area_min !== null && criteria.area_max !== null) {
    chips.push(`坪數 ${criteria.area_min}–${criteria.area_max}`);
  } else if (criteria.area_min !== null) {
    chips.push(`坪數 ≥ ${criteria.area_min}`);
  } else if (criteria.area_max !== null) {
    chips.push(`坪數 ≤ ${criteria.area_max}`);
  }

  const furniture = (criteria.furniture ?? []).filter(
    (item) => item.role === "required"
  );
  if (furniture.length > 0) {
    chips.push(
      "必要家具：" +
        furniture
          .map((item) => meta?.furniture[item.label] ?? item.label)
          .join("、")
    );
  }

  const amenities = (criteria.amenities ?? []).filter(
    (item) => item.role === "required"
  );
  if (amenities.length > 0) {
    chips.push(
      "必要設備：" +
        amenities
          .map((item) => meta?.amenities[item.label] ?? item.label)
          .join("、")
    );
  }

  return chips;
}

export function normalizedShares(
  weights: Weights,
  common: DimensionKey[]
): Weights {
  const shares: Weights = {
    traffic: 0,
    equipment: 0,
    space: 0,
    rent_burden: 0,
  };
  if (common.length === 0) return shares;
  const total = common.reduce((sum, key) => sum + weights[key], 0);
  for (const key of common) {
    shares[key] = total > 0 ? weights[key] / total : 1 / common.length;
  }
  return shares;
}

export function fitScore(
  item: PersonalItem,
  weights: Weights,
  common: DimensionKey[]
): number | null {
  if (common.length === 0) return null;
  const total = common.reduce((sum, key) => sum + weights[key], 0);
  if (total <= 0) {
    const values = common
      .map((key) => item.scores[key])
      .filter((value): value is number => value !== null);
    if (values.length === 0) return null;
    return Math.round(
      values.reduce((sum, value) => sum + value, 0) / values.length
    );
  }

  let weighted = 0;
  let used = 0;
  for (const key of common) {
    const score = item.scores[key];
    if (score === null) continue;
    weighted += weights[key] * score;
    used += weights[key];
  }
  return used > 0 ? Math.round(weighted / used) : null;
}

export type RankedPersonal = {
  item: PersonalItem;
  fit: number | null;
};

function hardRank(status: PersonalItem["hard"]["status"]): number {
  if (status === "pass" || status === "none") return 0;
  if (status === "unknown") return 1;
  return 2;
}

export function rankPersonal(
  items: PersonalItem[],
  weights: Weights,
  common: DimensionKey[]
): RankedPersonal[] {
  return items
    .map((item) => ({ item, fit: fitScore(item, weights, common) }))
    .sort((left, right) => {
      const hard = hardRank(left.item.hard.status) - hardRank(right.item.hard.status);
      if (hard !== 0) return hard;
      const fit = (right.fit ?? -1) - (left.fit ?? -1);
      if (fit !== 0) return fit;
      const quality =
        (right.item.quality.score ?? -1) - (left.item.quality.score ?? -1);
      if (quality !== 0) return quality;
      const rent = left.item.rent - right.item.rent;
      if (rent !== 0) return rent;
      return left.item.id - right.item.id;
    });
}

export function dimensionRaw(
  item: PersonalItem,
  key: DimensionKey,
  budget: number | null
): string {
  if (key === "traffic") {
    const value = validMrt(item);
    return value === null ? "缺少捷運距離" : `${formatNumber(value)} 公尺`;
  }
  if (key === "equipment") {
    return `${item.amenities.length} 項 591 設備`;
  }
  if (key === "space") {
    const value = validArea(item);
    return value === null ? "缺少坪數" : `${value} 坪`;
  }
  return budget
    ? `月租 ${formatNumber(item.rent)}／預算 ${formatNumber(budget)}`
    : `月租 ${formatNumber(item.rent)}`;
}

function dimensionLabel(key: DimensionKey): string {
  return DIMENSIONS.find((dimension) => dimension.key === key)?.label ?? key;
}

function scoreNote(key: DimensionKey, score: number): string {
  return key === "rent_burden"
    ? `預算餘裕 ${score}`
    : `同類百分位 ${score}`;
}

export function buildHighlights(
  item: PersonalItem,
  peers: PersonalItem[],
  weights: Weights,
  common: DimensionKey[],
  budget: number | null
): { strengths: string[]; tradeoffs: string[] } {
  const shares = normalizedShares(weights, common);
  const strengths = common
    .flatMap((key) => {
      const score = item.scores[key];
      return score === null
        ? []
        : [
            {
              key,
              score,
              contribution: shares[key] * score,
            },
          ];
    })
    .sort((left, right) => right.contribution - left.contribution)
    .slice(0, 2)
    .map(
      ({ key, score }) =>
        `${dimensionLabel(key)}：${dimensionRaw(item, key, budget)}（${scoreNote(key, score)}）`
    );

  const candidates: {
    key: DimensionKey;
    weight: number;
    text: string;
  }[] = [];

  if (common.includes("traffic")) {
    const itemMrt = validMrt(item);
    const distances = peers
      .map(validMrt)
      .filter((value): value is number => value !== null);
    const best = distances.length > 0 ? Math.min(...distances) : null;
    if (itemMrt !== null && best !== null && itemMrt > best) {
      candidates.push({
        key: "traffic",
        weight: shares.traffic,
        text: `捷運距離比最近者多 ${formatNumber(itemMrt - best)} 公尺`,
      });
    }
  }

  if (common.includes("space")) {
    const itemArea = validArea(item);
    const areas = peers
      .map(validArea)
      .filter((value): value is number => value !== null);
    const best = areas.length > 0 ? Math.max(...areas) : null;
    if (itemArea !== null && best !== null && itemArea < best) {
      candidates.push({
        key: "space",
        weight: shares.space,
        text: `坪數比最大者少 ${formatArea(best - itemArea)} 坪`,
      });
    }
  }

  if (common.includes("equipment")) {
    const best = Math.max(...peers.map((peer) => peer.amenities.length));
    if (item.amenities.length < best) {
      candidates.push({
        key: "equipment",
        weight: shares.equipment,
        text: `591 設備比最多者少 ${best - item.amenities.length} 項`,
      });
    }
  }

  if (common.includes("rent_burden")) {
    const best = Math.min(...peers.map((peer) => peer.rent));
    if (item.rent > best) {
      candidates.push({
        key: "rent_burden",
        weight: shares.rent_burden,
        text: `月租比最低者多 ${formatNumber(item.rent - best)} 元`,
      });
    }
  }

  const tradeoffs = candidates
    .sort((left, right) => right.weight - left.weight)
    .slice(0, 2)
    .map((candidate) => candidate.text);

  return { strengths, tradeoffs };
}

/** 四項權重固定 50；只計入本次房源共同具備資料的維度。 */
export function rankSystem(items: PersonalItem[], common: DimensionKey[]): RankedPersonal[] {
  return items.map((item) => ({ item, fit: common.length >= 2 ? fitScore(item, DEFAULT_WEIGHTS, common) : null }))
    .sort((left, right) => hardRank(left.item.hard.status) - hardRank(right.item.hard.status) || (right.fit ?? -1) - (left.fit ?? -1) || left.item.id - right.item.id);
}

import type {
  Criteria,
  PriorityCondition,
  PriorityKey,
  SearchPreferences,
} from "./types";

export const PRIORITY_OPTIONS: {
  key: PriorityKey;
  label: string;
  hint: string;
  kind: "boolean" | "quantity" | "distance" | "floor" | "area";
  thresholds?: number[];
  defaultThreshold?: number;
  thresholdLabels?: Record<number, string>;
}[] = [
  {
    key: "elevator",
    label: "有電梯",
    hint: "591 標示有電梯；未標示不代表沒有。",
    kind: "boolean",
  },
  {
    key: "mrt_500",
    label: "近捷運",
    hint: "選擇最近捷運站的距離範圍。",
    kind: "distance",
    thresholds: [300, 500, 700, 1000],
    defaultThreshold: 500,
  },
  {
    key: "bus_500",
    label: "離公車站近",
    hint: "選擇最近公車站牌的距離範圍。",
    kind: "distance",
    thresholds: [100, 200, 300, 500],
    defaultThreshold: 300,
  },
  {
    key: "area",
    label: "房屋坪數",
    hint: "選擇偏好的坪數區間；落在區間內會優先推薦。",
    kind: "area",
    thresholds: [0, 10, 20, 30, 40, 50],
    defaultThreshold: 20,
    thresholdLabels: {
      0: "10 坪以下",
      10: "10–20 坪",
      20: "20–30 坪",
      30: "30–40 坪",
      40: "40–50 坪",
      50: "50 坪以上",
    },
  },
  {
    key: "bathrooms",
    label: "衛浴較多",
    hint: "至少幾間衛浴；預設 1 間。",
    kind: "quantity",
    defaultThreshold: 1,
  },
  {
    key: "bedrooms",
    label: "房間較多",
    hint: "至少幾間臥室；預設 2 間。",
    kind: "quantity",
    defaultThreshold: 2,
  },
  {
    key: "high_floor",
    label: "喜歡高樓層",
    hint: "至少幾樓；樓層比例會作為相對優勢。",
    kind: "floor",
    defaultThreshold: 3,
  },
  {
    key: "parking",
    label: "有停車位",
    hint: "591 標示有車位；未標示不代表沒有。",
    kind: "boolean",
  },
];

export const PRIORITY_WEIGHTS: Record<number, number[]> = {
  0: [],
  1: [1],
  2: [0.6, 0.4],
  3: [0.5, 0.33, 0.17],
  4: [0.4, 0.3, 0.2, 0.1],
  5: [0.33, 0.27, 0.2, 0.13, 0.07],
  6: [0.3, 0.24, 0.18, 0.13, 0.09, 0.06],
  7: [0.27, 0.22, 0.17, 0.13, 0.09, 0.07, 0.05],
  8: [0.25, 0.2, 0.16, 0.13, 0.1, 0.07, 0.05, 0.04],
};

const STORAGE_KEY = "search_rank_preferences_v1";
const LEGACY_STORAGE_KEY = "search_rank_weights";
const PRIORITY_KEYS = new Set(PRIORITY_OPTIONS.map((item) => item.key));

export const EMPTY_SEARCH_PREFERENCES: SearchPreferences = {
  version: 1,
  priorities: [],
};

export function hasSearchConditions(criteria: Criteria): boolean {
  const types = new Set(criteria.rental_types);
  return (
    criteria.rent_min !== null ||
    criteria.rent_max !== null ||
    criteria.districts.length > 0 ||
    (types.size > 0 && types.size < 4) ||
    criteria.bedrooms !== null ||
    criteria.living_rooms !== null ||
    criteria.bathrooms !== null ||
    criteria.area_min !== null ||
    criteria.area_max !== null ||
    criteria.furniture.length > 0 ||
    criteria.amenities.length > 0 ||
    (criteria.keywords?.length ?? 0) > 0
  );
}

export function priorityShare(count: number, index: number): number {
  return PRIORITY_WEIGHTS[count]?.[index] ?? 0;
}

export function reorderPriorities(
  preferences: SearchPreferences,
  from: number,
  to: number
): SearchPreferences {
  if (
    from === to ||
    from < 0 ||
    to < 0 ||
    from >= preferences.priorities.length ||
    to >= preferences.priorities.length
  ) {
    return preferences;
  }
  const priorities = [...preferences.priorities];
  const [moved] = priorities.splice(from, 1);
  priorities.splice(to, 0, moved);
  return { ...preferences, priorities };
}

// 拖曳放手時依 key 套用預覽順序；key 集合不符就原樣回傳，避免遺失門檻值。
export function applyPriorityOrder(
  preferences: SearchPreferences,
  keys: PriorityKey[]
): SearchPreferences {
  const byKey = new Map(preferences.priorities.map((item) => [item.key, item]));
  if (
    keys.length !== preferences.priorities.length ||
    new Set(keys).size !== keys.length
  ) {
    return preferences;
  }
  const priorities = keys.map((key) => byKey.get(key));
  if (priorities.some((item) => item === undefined)) return preferences;
  return {
    ...preferences,
    priorities: priorities as SearchPreferences["priorities"],
  };
}

export function priorityThreshold(
  condition: PriorityCondition,
  criteria?: Criteria
): number | null {
  if (condition.threshold !== null && condition.threshold !== undefined) {
    return condition.threshold;
  }
  if (
    criteria &&
    (condition.key === "bedrooms" ||
      condition.key === "bathrooms" ||
      condition.key === "living_rooms")
  ) {
    return criteria[condition.key];
  }
  return (
    PRIORITY_OPTIONS.find((item) => item.key === condition.key)
      ?.defaultThreshold ?? null
  );
}

export function prefillPriorityThresholds(
  preferences: SearchPreferences,
  criteria: Criteria
): SearchPreferences {
  return {
    ...preferences,
    priorities: preferences.priorities.map((condition) => {
      if (
        condition.threshold !== null &&
        condition.threshold !== undefined
      ) {
        return condition;
      }
      const value = priorityThreshold(condition, criteria);
      return value === null ? condition : { ...condition, threshold: value };
    }),
  };
}

function validPreferences(value: unknown): SearchPreferences {
  if (!value || typeof value !== "object") return EMPTY_SEARCH_PREFERENCES;
  const stored = value as { version?: unknown; priorities?: unknown };
  if (stored.version !== 1 || !Array.isArray(stored.priorities)) {
    return EMPTY_SEARCH_PREFERENCES;
  }
  const priorities: PriorityCondition[] = [];
  for (const item of stored.priorities) {
    if (priorities.length >= 8) break;
    if (!item || typeof item !== "object") continue;
    const condition = item as { key?: unknown; threshold?: unknown };
    if (
      typeof condition.key !== "string" ||
      !PRIORITY_KEYS.has(condition.key as PriorityKey)
    ) {
      continue;
    }
    const key = condition.key as PriorityKey;
    if (priorities.some((existing) => existing.key === key)) continue;
    let threshold: number | null = null;
    if (
      typeof condition.threshold === "number" &&
      Number.isFinite(condition.threshold)
    ) {
      const option = PRIORITY_OPTIONS.find((entry) => entry.key === key);
      const rounded = Math.round(condition.threshold);
      if (option?.kind === "distance") {
        threshold = option.thresholds?.includes(rounded)
          ? rounded
          : (option.defaultThreshold ?? null);
      } else if (option?.kind === "area") {
        threshold = option.thresholds?.includes(rounded)
          ? rounded
          : (option.defaultThreshold ?? null);
      } else if (option?.kind === "quantity" || option?.kind === "floor") {
        threshold = Math.min(50, Math.max(0, rounded));
      }
    }
    priorities.push({ key, threshold });
  }
  return { version: 1, priorities };
}

export function saveSearchPreferences(preferences: SearchPreferences): void {
  if (typeof window === "undefined") return;
  localStorage.setItem(STORAGE_KEY, JSON.stringify(preferences));
  localStorage.removeItem(LEGACY_STORAGE_KEY);
}

export function loadSearchPreferences(): SearchPreferences {
  if (typeof window === "undefined") return EMPTY_SEARCH_PREFERENCES;
  try {
    localStorage.removeItem(LEGACY_STORAGE_KEY);
    return validPreferences(
      JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "null")
    );
  } catch {
    return EMPTY_SEARCH_PREFERENCES;
  }
}

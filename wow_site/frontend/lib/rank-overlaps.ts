import { PRIORITY_OPTIONS, priorityShare, priorityThreshold } from "./search-rank";
import type {
  Criteria,
  PriorityKey,
  RankMeta,
  SearchPreferences,
} from "./types";

export type RankOverlapOptions = {
  amenities: Record<string, string>;
  furniture: Record<string, string>;
  basicItemKeys?: string[];
  medians?: RankMeta["medians"] | null;
};

export type RankOverlap = {
  id: string;
  kind: "hard_priority";
  severity: "warning";
  label: string;
  title: string;
  priorityKey: PriorityKey;
  priorityIndex: number;
  priorityShare: number;
  requiredKey?: string;
  scope: "all_candidates" | "whole_floor_candidates" | "mixed_possible";
  canStillDifferentiate: boolean;
  suggestedThreshold?: number;
  provenFacts: string[];
  caveats: string[];
  actions: ("remove_priority" | "remove_required" | "suggest_threshold")[];
};

function reverseLabels(labels: Record<string, string>): Map<string, string> {
  return new Map(Object.entries(labels).map(([key, label]) => [label, key]));
}

function priorityLabel(key: PriorityKey): string {
  return PRIORITY_OPTIONS.find((option) => option.key === key)?.label ?? key;
}

export function detectRankOverlaps(
  criteria: Criteria,
  preferences: SearchPreferences,
  options: RankOverlapOptions
): RankOverlap[] {
  const overlaps: RankOverlap[] = [];
  const amenityByLabel = reverseLabels(options.amenities);
  const requiredAmenities = criteria.amenities.filter(
    (item) => item.role === "required"
  );
  const requiredAmenityByKey = new Map<string, string>();
  for (const item of requiredAmenities) {
    const key = options.amenities[item.label]
      ? item.label
      : amenityByLabel.get(item.label);
    if (key) {
      requiredAmenityByKey.set(key, options.amenities[key] ?? item.label);
    }
  }

  for (const [priorityKey, amenityKey] of [
    ["elevator", "has_elevator"],
    ["parking", "has_parking"],
  ] as const) {
    const hardLabel = requiredAmenityByKey.get(amenityKey);
    if (!hardLabel) continue;
    const priorityIndex = preferences.priorities.findIndex(
      (condition) => condition.key === priorityKey
    );
    if (priorityIndex < 0) continue;
    const share = priorityShare(
      preferences.priorities.length,
      priorityIndex
    );
    const label = priorityLabel(priorityKey);
    overlaps.push({
      id: `hard-priority-${priorityKey}`,
      kind: "hard_priority",
      severity: "warning",
      label,
      title: `${hardLabel}同時出現在必要設施與優先條件。若不將其中一個移除則會無法計算分數`,
      priorityKey,
      priorityIndex,
      priorityShare: share,
      requiredKey: amenityKey,
      scope: "all_candidates",
      canStillDifferentiate: false,
      provenFacts: [],
      caveats: [],
      actions: ["remove_required", "remove_priority"],
    });
  }

  const typeSet = new Set(criteria.rental_types);
  const includesWholeFloor = typeSet.size === 0 || typeSet.has(1);
  const onlyWholeFloor = typeSet.size === 1 && typeSet.has(1);

  if (includesWholeFloor) {
    const roomConditions = [
      { key: "bedrooms", label: "臥室", field: "bedrooms", unit: "房" },
      { key: "bathrooms", label: "衛浴", field: "bathrooms", unit: "間衛浴" },
      { key: "living_rooms", label: "客廳", field: "living_rooms", unit: "廳" },
    ] as const;

    for (const room of roomConditions) {
      const hardValue = criteria[room.field];
      if (hardValue === null) continue;
      const priorityIndex = preferences.priorities.findIndex(
        (condition) => condition.key === room.key
      );
      if (priorityIndex < 0) continue;

      const condition = preferences.priorities[priorityIndex];
      const threshold = priorityThreshold(condition, criteria);
      if (threshold === null || threshold > hardValue) continue;

      const share = priorityShare(
        preferences.priorities.length,
        priorityIndex
      );
      const provenFacts = [
        `必要條件：整層住家至少 ${hardValue} ${room.unit}。`,
        `優先條件：至少 ${threshold} ${room.unit}。`,
        `門檻 ${threshold} ≤ 必要值 ${hardValue}，因此所有整層住家候選人都已符合優先條件，這部分分數已被必要條件保證。`,
      ];
      const caveats: string[] = [];
      if (!onlyWholeFloor) {
        caveats.push(
          "其他房型不受必要格局限制，仍可能讓這項優先條件產生部分差異；提醒只適用於整層住家。"
        );
      } else {
        caveats.push(
          "本次候選僅包含整層住家，因此這項優先條件對所有候選人都沒有額外區分力。"
        );
      }

      const suggestedThreshold =
        hardValue < 50 ? hardValue + 1 : undefined;
      overlaps.push({
        id: `room-${room.key}`,
        kind: "hard_priority",
        severity: "warning",
        label: room.label,
        title: `${room.label}必要條件已保證優先條件`,
        priorityKey: room.key,
        priorityIndex,
        priorityShare: share,
        scope: onlyWholeFloor ? "all_candidates" : "mixed_possible",
        canStillDifferentiate: !onlyWholeFloor,
        suggestedThreshold,
        provenFacts,
        caveats,
        actions: suggestedThreshold
          ? ["suggest_threshold", "remove_priority"]
          : ["remove_priority"],
      });
    }
  }

  return overlaps.sort((left, right) => {
    if (left.priorityIndex !== right.priorityIndex) {
      return left.priorityIndex - right.priorityIndex;
    }
    return left.id.localeCompare(right.id);
  });
}

export function removePriority(
  preferences: SearchPreferences,
  key: PriorityKey
): SearchPreferences {
  return {
    ...preferences,
    priorities: preferences.priorities.filter((item) => item.key !== key),
  };
}

export function syncPriorityThreshold(
  preferences: SearchPreferences,
  key: PriorityKey,
  threshold: number
): SearchPreferences {
  return {
    ...preferences,
    priorities: preferences.priorities.map((item) =>
      item.key === key ? { ...item, threshold } : item
    ),
  };
}

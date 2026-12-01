import { PRIORITY_OPTIONS } from "./search-rank";
import type { Card, Criteria, PriorityRankItem } from "./types";

export type CardMatchLines = {
  required: string[];
  preferred: string[];
  priority: string[];
  unmatched: string[];
};

function priorityLabel(item: PriorityRankItem): string {
  const option = PRIORITY_OPTIONS.find((entry) => entry.key === item.key);
  if (item.threshold === null) return item.label;
  if (option?.kind === "distance") {
    return `${item.label} ≤ ${item.threshold} m`;
  }
  if (option?.kind === "area") {
    return `${item.label} ${
      option.thresholdLabels?.[item.threshold] ?? item.threshold
    }`;
  }
  if (option?.kind === "quantity" || option?.kind === "floor") {
    return `${item.label} ≥ ${item.threshold}`;
  }
  return item.label;
}

function basicStatus(item: {
  label: string;
  status: string;
  evidence: string;
}): string {
  if (item.status === "matched") return item.label;
  if (item.evidence.includes("591 未標示")) return `${item.label}（未標示）`;
  if (item.evidence.includes("尚未推論")) return `${item.label}（未確認）`;
  if (item.evidence.includes("未偵測到")) return `${item.label}（未符合）`;
  return `${item.label}（未符合）`;
}

function priorityStatus(item: PriorityRankItem): string {
  if (item.status === "matched") return priorityLabel(item);
  if (item.status === "unknown") return `${priorityLabel(item)}（未確認）`;
  if (item.status === "na") return `${priorityLabel(item)}（不適用）`;
  return `${priorityLabel(item)}（未符合）`;
}

export function buildCardMatchLines(
  card: Card,
  criteria: Criteria | null | undefined,
  labels?: {
    amenities: Record<string, string>;
    furniture: Record<string, string>;
  }
): CardMatchLines {
  const required: string[] = [];
  const preferred: string[] = [];
  const priority: string[] = [];
  const unmatched: string[] = [];

  if (criteria) {
    for (const item of criteria.amenities) {
      if (item.role === "required") {
        required.push(labels?.amenities[item.label] ?? item.label);
      }
    }
    for (const item of criteria.furniture) {
      if (item.role === "required") {
        required.push(labels?.furniture[item.label] ?? item.label);
      }
    }
    if (card.kind === 1) {
      if (criteria.bedrooms !== null) required.push(`至少 ${criteria.bedrooms} 房`);
      if (criteria.living_rooms !== null) required.push(`至少 ${criteria.living_rooms} 廳`);
      if (criteria.bathrooms !== null) required.push(`至少 ${criteria.bathrooms} 衛`);
    }
  }

  for (const item of card.rank?.basic?.items ?? []) {
    if (item.status === "matched") {
      preferred.push(item.label);
    } else {
      unmatched.push(basicStatus(item));
    }
  }

  for (const item of card.rank?.priority?.items ?? []) {
    if (item.status === "matched") {
      priority.push(priorityLabel(item));
    } else {
      unmatched.push(priorityStatus(item));
    }
  }

  return { required, preferred, priority, unmatched };
}

export function summarizeLine(items: string[], limit = 3): string {
  if (items.length <= limit) return items.join("、");
  return `${items.slice(0, limit).join("、")}　+${items.length - limit} 項`;
}

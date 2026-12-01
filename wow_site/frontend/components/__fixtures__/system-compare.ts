import type { PersonalCompareResponse, PersonalItem } from "@/lib/types";
export function compareItem(id: number, score: number | null): PersonalItem {
  return {
    id, title: `測試好窩 ${id}`, rent: 18000 + id * 100, kind: 2, rental_type: "獨立套房", district: "中山區",
    area_ping: 10, bedrooms: null, living_rooms: null, bathrooms: 1, floor: 3, total_floor: 5,
    mrt_distance_m: 400, image_url: null, source_url: null, furniture: [], amenities: ["冷氣"],
    preferred_hits: 0, preferred_total: 0, preferred_matched: [], inferred: false,
    scores: { traffic: 80, equipment: score, space: score, rent_burden: 10 },
    quality: { score, parts: { space: score, equipment: score } }, cohort: null,
    hard: { status: "none", checks: [] }, rent_context: { per_ping: 1800, cohort_percentile: 50 }, confirm: [],
  };
}
export const compareData: PersonalCompareResponse = {
  items: [compareItem(2, 60), compareItem(1, 90), compareItem(3, null)],
  common_dimensions: ["equipment", "space"], excluded_dimensions: [],
  rent_summary: { min: 18100, median: 18200, max: 18300, mixed_types: false },
  applied_criteria: null, rankable: true,
};

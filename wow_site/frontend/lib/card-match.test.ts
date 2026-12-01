import { test } from "vitest";
import assert from "node:assert/strict";
import { buildCardMatchLines, summarizeLine } from "./card-match";
import type { Card, Criteria } from "./types";

function criteria(overrides: Partial<Criteria> = {}): Criteria {
  return {
    rent_min: null,
    rent_max: 20000,
    rental_types: [1],
    districts: ["大安區"],
    bedrooms: 3,
    living_rooms: null,
    bathrooms: null,
    area_min: null,
    area_max: null,
    furniture: [{ label: "窗戶", role: "required" }],
    amenities: [{ label: "電梯", role: "required" }],
    page: 1,
    page_size: 20,
    ...overrides,
  };
}

function card(overrides: Partial<Card> = {}): Card {
  return {
    id: 1,
    title: "測試房屋",
    rent: 18000,
    kind: 1,
    rental_type: "整層住家",
    district: "大安區",
    area_ping: 20,
    bedrooms: 3,
    living_rooms: 1,
    bathrooms: 1,
    floor: 5,
    total_floor: 10,
    mrt_distance_m: 280,
    image_url: null,
    image_count: 1,
    source_url: null,
    furniture: ["window"],
    amenities: ["has_elevator", "has_tv"],
    preferred_hits: 1,
    preferred_total: 2,
    preferred_matched: ["has_tv"],
    inferred: true,
    rank: {
      final_score: 75,
      basic_score: 30,
      priority_score: 45,
      basic: {
        score: 30,
        raw_score: 30,
        max_score: 40,
        selected_weight: 8,
        matched_weight: 6,
        coverage: 1,
        items: [
          {
            key: "has_tv",
            label: "電視",
            role: "preferred",
            weight: 6,
            status: "matched",
            evidence: "591 標示",
          },
          {
            key: "has_sofa",
            label: "沙發",
            role: "preferred",
            weight: 6,
            status: "unknown",
            evidence: "591 未標示（不代表沒有）",
          },
          {
            key: "mirror",
            label: "鏡子",
            role: "preferred",
            weight: 2.4,
            status: "unknown",
            evidence: "照片尚未推論",
          },
        ],
      },
      priority: {
        score: 45,
        raw_score: 45,
        max_score: 60,
        coverage: 1,
        unknown_keys: ["high_floor"],
        na_keys: [],
        items: [
          {
            rank: 1,
            key: "mrt_500",
            label: "捷運距離",
            weight: 0.5,
            max_score: 30,
            condition_score: 30,
            requirement_fit: 1,
            relative_advantage: 0.5,
            status: "matched",
            value: 280,
            threshold: 500,
            median: 300,
            evidence: ["距離捷運 280m，符合 500m"],
          },
          {
            rank: 2,
            key: "bedrooms",
            label: "臥室數量",
            weight: 0.33,
            max_score: 19.8,
            condition_score: 13.86,
            requirement_fit: 0,
            relative_advantage: 0,
            status: "not_matched",
            value: 3,
            threshold: 4,
            median: 2,
            evidence: ["臥室 3，未達至少 4"],
          },
          {
            rank: 3,
            key: "high_floor",
            label: "高樓層",
            weight: 0.17,
            max_score: 10.2,
            condition_score: 5.1,
            requirement_fit: null,
            relative_advantage: 0,
            status: "unknown",
            value: null,
            threshold: 3,
            median: null,
            evidence: ["缺少實際樓層"],
          },
        ],
      },
      unknown: ["high_floor"],
      coverage: 1,
      reliable: true,
    },
    ...overrides,
  };
}

test("separates necessary, bonus, priority, and unmatched items", () => {
  const lines = buildCardMatchLines(card(), criteria());

  assert.deepEqual(lines.required, ["電梯", "窗戶", "至少 3 房"]);
  assert.deepEqual(lines.preferred, ["電視"]);
  assert.deepEqual(lines.priority, ["捷運距離 ≤ 500 m"]);
  assert.ok(lines.unmatched.includes("沙發（未標示）"));
  assert.ok(lines.unmatched.includes("鏡子（未確認）"));
  assert.ok(lines.unmatched.includes("臥室數量 ≥ 4（未符合）"));
  assert.ok(lines.unmatched.includes("高樓層 ≥ 3（未確認）"));
});

test("labels an area priority with its band", () => {
  const base = card();
  const withArea = card({
    rank: {
      ...base.rank!,
      priority: {
        ...base.rank!.priority,
        items: [
          {
            rank: 1,
            key: "area",
            label: "房屋坪數",
            weight: 1,
            max_score: 60,
            condition_score: 60,
            requirement_fit: 1,
            relative_advantage: null,
            status: "matched",
            value: 25,
            threshold: 20,
            median: 22,
            evidence: ["坪數 25 坪，符合 20–30 坪"],
          },
        ],
      },
    },
  });

  const lines = buildCardMatchLines(withArea, criteria());
  assert.deepEqual(lines.priority, ["房屋坪數 20–30 坪"]);
});

test("distinguishes 591 not marked from AI not detected", () => {
  const lines = buildCardMatchLines(card(), criteria());
  assert.ok(lines.unmatched.includes("沙發（未標示）"));
  assert.ok(!lines.unmatched.includes("沙發（未符合）"));
});

test("summarizeLine adds +X for overflow", () => {
  assert.equal(summarizeLine(["a", "b", "c"]), "a、b、c");
  assert.equal(summarizeLine(["a", "b", "c", "d", "e"]), "a、b、c　+2 項");
});

test("without rank shows necessary conditions only", () => {
  const lines = buildCardMatchLines(card({ rank: null }), criteria());
  assert.deepEqual(lines.required, ["電梯", "窗戶", "至少 3 房"]);
  assert.deepEqual(lines.preferred, []);
  assert.deepEqual(lines.priority, []);
  assert.deepEqual(lines.unmatched, []);
});

test("maps backend amenity and furniture keys to display labels", () => {
  const lines = buildCardMatchLines(
    card({ rank: null }),
    criteria({
      amenities: [{ label: "has_elevator", role: "required" }],
      furniture: [{ label: "window", role: "required" }],
    }),
    {
      amenities: { has_elevator: "電梯" },
      furniture: { window: "窗戶" },
    }
  );
  assert.deepEqual(lines.required, ["電梯", "窗戶", "至少 3 房"]);
});

test("partial rank payload does not throw", () => {
  const lines = buildCardMatchLines(
    card({ rank: { final_score: 12 } as Card["rank"] }),
    criteria()
  );
  assert.deepEqual(lines.required, ["電梯", "窗戶", "至少 3 房"]);
  assert.deepEqual(lines.preferred, []);
  assert.deepEqual(lines.priority, []);
  assert.deepEqual(lines.unmatched, []);
});

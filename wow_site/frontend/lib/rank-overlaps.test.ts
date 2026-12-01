import { test } from "vitest";
import assert from "node:assert/strict";
import {
  detectRankOverlaps,
  removePriority,
  syncPriorityThreshold,
  type RankOverlapOptions,
} from "./rank-overlaps";
import type { Criteria, PriorityKey, SearchPreferences } from "./types";

function makeCriteria(overrides: Partial<Criteria> = {}): Criteria {
  return {
    rent_min: null,
    rent_max: 20000,
    rental_types: [1, 2, 3, 4],
    districts: ["大安區"],
    bedrooms: null,
    living_rooms: null,
    bathrooms: null,
    area_min: null,
    area_max: null,
    furniture: [],
    amenities: [],
    page: 1,
    page_size: 20,
    ...overrides,
  };
}

function makePreferences(keys: PriorityKey[]): SearchPreferences {
  return {
    version: 1,
    priorities: keys.map((key) => ({ key, threshold: null })),
  };
}

const options: RankOverlapOptions = {
  amenities: {
    has_elevator: "電梯",
    has_parking: "車位",
    has_tv: "電視",
  },
  furniture: { window: "窗戶" },
  basicItemKeys: [
    "has_tv",
    "has_sofa",
    "has_gas",
    "has_wardrobe",
    "bathtub",
    "range_hood",
    "mirror",
    "microwave",
    "sink",
    "exhaust_fan",
    "window",
  ],
  medians: { bedrooms: 2, bathrooms: 1, living_rooms: 1 },
};

test("電梯重疊是非阻擋警告，提供移除必要與移除優先", () => {
  const criteria = makeCriteria({
    amenities: [{ label: "has_elevator", role: "required" }],
  });
  const preferences = makePreferences(["elevator", "mrt_500", "bedrooms"]);
  const overlap = detectRankOverlaps(criteria, preferences, options).find(
    (item) => item.priorityKey === "elevator"
  );

  assert.ok(overlap);
  assert.equal(overlap.severity, "warning");
  assert.equal(overlap.requiredKey, "has_elevator");
  assert.equal(overlap.canStillDifferentiate, false);
  assert.match(overlap.title, /同時出現在必要設施與優先條件/);
  assert.deepEqual(overlap.actions, ["remove_required", "remove_priority"]);
  assert.deepEqual(overlap.provenFacts, []);
});

test("車位重疊與電梯分開偵測", () => {
  const criteria = makeCriteria({
    amenities: [{ label: "車位", role: "required" }],
  });
  const preferences = makePreferences(["parking", "mrt_500", "elevator"]);
  const overlap = detectRankOverlaps(criteria, preferences, options).find(
    (item) => item.priorityKey === "parking"
  );

  assert.ok(overlap);
  assert.equal(overlap.requiredKey, "has_parking");
  assert.ok(overlap.actions.includes("remove_required"));
});

test("房 M <= N 時顯示非阻擋提醒並建議 N+1", () => {
  const criteria = makeCriteria({
    rental_types: [1],
    bedrooms: 3,
  });
  const preferences = {
    version: 1,
    priorities: [
      { key: "bedrooms", threshold: 2 },
      { key: "mrt_500", threshold: null },
      { key: "elevator", threshold: null },
    ],
  } satisfies SearchPreferences;
  const overlap = detectRankOverlaps(criteria, preferences, options).find(
    (item) => item.priorityKey === "bedrooms"
  );

  assert.ok(overlap);
  assert.equal(overlap.suggestedThreshold, 4);
  assert.ok(overlap.actions.includes("suggest_threshold"));
  assert.ok(overlap.actions.includes("remove_priority"));
  assert.ok(!overlap.actions.includes("remove_required"));
  assert.match(overlap.provenFacts.join(" "), /至少 3 房/);
  assert.match(overlap.provenFacts.join(" "), /分數已被必要條件保證/);
  assert.match(overlap.caveats.join(" "), /僅包含整層住家/);
});

test("房 M > N 時不顯示重疊提醒", () => {
  const criteria = makeCriteria({
    rental_types: [1],
    bedrooms: 3,
  });
  const preferences = {
    version: 1,
    priorities: [
      { key: "bedrooms", threshold: 4 },
      { key: "mrt_500", threshold: null },
      { key: "elevator", threshold: null },
    ],
  } satisfies SearchPreferences;
  const overlaps = detectRankOverlaps(criteria, preferences, options);

  assert.equal(
    overlaps.some((item) => item.priorityKey === "bedrooms"),
    false
  );
});

test("混合房型時提醒只針對整層住家", () => {
  const criteria = makeCriteria({
    rental_types: [1, 2],
    bedrooms: 3,
  });
  const preferences = {
    version: 1,
    priorities: [
      { key: "bedrooms", threshold: 2 },
      { key: "mrt_500", threshold: null },
      { key: "elevator", threshold: null },
    ],
  } satisfies SearchPreferences;
  const overlap = detectRankOverlaps(criteria, preferences, options).find(
    (item) => item.priorityKey === "bedrooms"
  );

  assert.ok(overlap);
  assert.equal(overlap.scope, "mixed_possible");
  assert.equal(overlap.canStillDifferentiate, true);
  assert.match(overlap.caveats.join(" "), /其他房型/);
});

test("搜尋房型沒有整層住家時，不產生房間重疊警告", () => {
  const criteria = makeCriteria({
    rental_types: [2, 3, 4],
    bedrooms: 3,
  });
  const preferences = {
    version: 1,
    priorities: [
      { key: "bedrooms", threshold: 2 },
      { key: "mrt_500", threshold: null },
      { key: "elevator", threshold: null },
    ],
  } satisfies SearchPreferences;
  const overlaps = detectRankOverlaps(criteria, preferences, options);

  assert.equal(
    overlaps.some((item) => item.priorityKey === "bedrooms"),
    false
  );
});

test("必要 BasicScore 項目不再產生固定底分提示", () => {
  const criteria = makeCriteria({
    amenities: [{ label: "電視", role: "required" }],
  });
  const overlaps = detectRankOverlaps(criteria, makePreferences([]), options);

  assert.equal(overlaps.length, 0);
});

test("移除與建議門檻只修改指定的優先條件", () => {
  const preferences: SearchPreferences = {
    version: 1,
    priorities: [
      { key: "bedrooms", threshold: 2 },
      { key: "mrt_500", threshold: null },
      { key: "elevator", threshold: null },
    ],
  };

  const removed = removePriority(preferences, "mrt_500");
  assert.deepEqual(
    removed.priorities.map((item) => item.key),
    ["bedrooms", "elevator"]
  );

  const suggested = syncPriorityThreshold(preferences, "bedrooms", 4);
  const bedroom = suggested.priorities.find((item) => item.key === "bedrooms");
  assert.ok(bedroom);
  assert.equal(bedroom.threshold, 4);
  assert.equal(
    preferences.priorities.find((item) => item.key === "bedrooms")?.threshold,
    2
  );
});

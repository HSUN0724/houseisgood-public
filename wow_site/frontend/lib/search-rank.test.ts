import { test } from "vitest";
import assert from "node:assert/strict";
import {
  PRIORITY_WEIGHTS,
  applyPriorityOrder,
  loadSearchPreferences,
  priorityShare,
  reorderPriorities,
  saveSearchPreferences,
} from "./search-rank";
import type { SearchPreferences } from "./types";

test("priority weights cover 0–8 and sum to one", () => {
  assert.deepEqual(Object.keys(PRIORITY_WEIGHTS).sort(), [
    "0",
    "1",
    "2",
    "3",
    "4",
    "5",
    "6",
    "7",
    "8",
  ]);
  for (const [count, weights] of Object.entries(PRIORITY_WEIGHTS)) {
    assert.equal(weights.length, Number(count));
    if (Number(count) > 0) {
      assert.ok(Math.abs(weights.reduce((sum, weight) => sum + weight, 0) - 1) < 1e-9);
    }
  }
  assert.equal(priorityShare(1, 0), 1);
  assert.equal(priorityShare(2, 0), 0.6);
  assert.equal(priorityShare(6, 5), 0.06);
  assert.equal(priorityShare(7, 6), 0.05);
  assert.equal(priorityShare(8, 7), 0.04);
});

test("loads distance thresholds above 50 and caps at 8 priorities", () => {
  const priorities = [
    { key: "mrt_500" as const, threshold: 500 },
    { key: "bus_500" as const, threshold: 300 },
    { key: "elevator" as const, threshold: 99 },
    { key: "bedrooms" as const, threshold: 2 },
    { key: "bathrooms" as const, threshold: 1 },
    { key: "high_floor" as const, threshold: 3 },
    { key: "parking" as const, threshold: null },
    { key: "area" as const, threshold: 20 },
    { key: "living_rooms" as const, threshold: 1 },
  ];
  saveSearchPreferences({ version: 1, priorities });
  const loaded = loadSearchPreferences();
  assert.equal(loaded.priorities.length, 8);
  assert.equal(loaded.priorities[0].threshold, 500);
  assert.equal(loaded.priorities[1].threshold, 300);
  assert.equal(loaded.priorities[2].threshold, null);
  assert.equal(loaded.priorities[7].key, "area");
});

test("loads area band thresholds and falls back to the default", () => {
  saveSearchPreferences({
    version: 1,
    priorities: [{ key: "area", threshold: 30 }],
  });
  assert.equal(loadSearchPreferences().priorities[0].threshold, 30);

  saveSearchPreferences({
    version: 1,
    priorities: [{ key: "area", threshold: 25 }],
  });
  assert.equal(loadSearchPreferences().priorities[0].threshold, 20);
});

test("reorderPriorities moves one item and keeps the rest in order", () => {
  const preferences: SearchPreferences = {
    version: 1,
    priorities: [
      { key: "elevator", threshold: null },
      { key: "mrt_500", threshold: null },
      { key: "bedrooms", threshold: 2 },
    ],
  };

  const moved = reorderPriorities(preferences, 0, 2);
  assert.deepEqual(
    moved.priorities.map((item) => item.key),
    ["mrt_500", "bedrooms", "elevator"]
  );
  assert.deepEqual(
    preferences.priorities.map((item) => item.key),
    ["elevator", "mrt_500", "bedrooms"]
  );
  assert.equal(reorderPriorities(preferences, -1, 2), preferences);
  assert.equal(reorderPriorities(preferences, 0, 3), preferences);
});

test("applyPriorityOrder follows dragged key order and keeps thresholds", () => {
  const preferences: SearchPreferences = {
    version: 1,
    priorities: [
      { key: "elevator", threshold: null },
      { key: "mrt_500", threshold: 500 },
      { key: "bedrooms", threshold: 2 },
    ],
  };

  const applied = applyPriorityOrder(preferences, [
    "bedrooms",
    "elevator",
    "mrt_500",
  ]);
  assert.deepEqual(
    applied.priorities.map((item) => item.key),
    ["bedrooms", "elevator", "mrt_500"]
  );
  assert.equal(applied.priorities[2].threshold, 500);
  assert.equal(applied.priorities[0].threshold, 2);
  assert.equal(applyPriorityOrder(preferences, ["bedrooms"]), preferences);
  assert.equal(
    applyPriorityOrder(preferences, ["bedrooms", "bedrooms", "elevator"]),
    preferences
  );
  assert.equal(
    applyPriorityOrder(preferences, ["bedrooms", "elevator", "parking"]),
    preferences
  );
});

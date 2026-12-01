import { test } from "vitest";
import assert from "node:assert/strict";
import {
  buildCriteriaHref,
  buildSearchHref,
  parseSearchFilters,
} from "./search-url";
import type { Criteria } from "./types";

const baseCriteria: Criteria = {
  rent_min: null,
  rent_max: null,
  rental_types: [1, 2, 3, 4],
  districts: [],
  bedrooms: null,
  living_rooms: null,
  bathrooms: null,
  area_min: null,
  area_max: null,
  furniture: [],
  amenities: [],
  page: 1,
  page_size: 20,
};

function queryOf(href: string): string {
  return new URL(href, "https://example.test").search;
}

test("empty quick filters land on the search page without a query", () => {
  assert.equal(
    buildSearchHref({ districts: [], rentMax: null, types: [] }),
    "/search"
  );
});

test("quick filters round-trip through the query string", () => {
  const href = buildSearchHref({
    districts: ["大安區", "信義區"],
    rentMax: 20000,
    types: [1, 3],
  });
  assert.ok(href.startsWith("/search?"));
  assert.deepEqual(parseSearchFilters(queryOf(href)), {
    form: {
      districts: ["大安區", "信義區"],
      rent_max: "20000",
      types: [1, 3],
    },
    page: 1,
  });
});

test("full criteria round-trip through the query string", () => {
  const criteria: Criteria = {
    ...baseCriteria,
    rent_max: 25000,
    rental_types: [1, 3],
    districts: ["大安區"],
    bedrooms: 2,
    living_rooms: 1,
    bathrooms: 1,
    area_min: 10,
    area_max: 30,
    furniture: [{ label: "has_air_conditioner", role: "required" }],
    amenities: [{ label: "has_gas", role: "preferred" }],
    page: 2,
  };
  const parsed = parseSearchFilters(queryOf(buildCriteriaHref(criteria)));
  assert.deepEqual(parsed, {
    form: {
      districts: ["大安區"],
      rent_max: "25000",
      types: [1, 3],
      bedrooms: "2",
      living_rooms: "1",
      bathrooms: "1",
      area_min: "10",
      area_max: "30",
      roles: { has_air_conditioner: "required" },
      amenityRoles: { has_gas: "preferred" },
    },
    page: 2,
  });
});

test("renovation tiers round-trip and unknown tiers are dropped", () => {
  const href = buildCriteriaHref({
    ...baseCriteria,
    renovation_tiers: ["standard", "premium"],
  });
  assert.equal(href, "/search?renovation=standard%2Cpremium");
  assert.deepEqual(parseSearchFilters(queryOf(href)), {
    form: { renovationTiers: ["standard", "premium"] },
    page: 1,
  });
  assert.deepEqual(parseSearchFilters("?renovation=premium,luxury,premium"), {
    form: { renovationTiers: ["premium"] },
    page: 1,
  });
});

test("rent bounds both survive the URL", () => {
  const href = buildCriteriaHref({
    ...baseCriteria,
    rent_min: 10000,
    rent_max: 20000,
  });
  assert.equal(href, "/search?rent_min=10000&rent_max=20000");
  assert.deepEqual(parseSearchFilters("?rent_min=10000&rent_max=20000"), {
    form: { rent_min: "10000", rent_max: "20000" },
    page: 1,
  });
});

test("defaults and the first page are omitted from the URL", () => {
  const href = buildCriteriaHref({
    ...baseCriteria,
    rent_max: 25000,
    rental_types: [1, 2, 3, 4],
  });
  assert.equal(href, "/search?rent_max=25000");
});

test("no selected type means all kinds and stays out of the URL", () => {
  assert.equal(
    buildCriteriaHref({ ...baseCriteria, rental_types: [] }),
    "/search"
  );
});

test("invalid and duplicate query values are ignored", () => {
  assert.equal(parseSearchFilters("?rent_max=abc&page=-3"), null);
  assert.deepEqual(parseSearchFilters("?types=9,1,1"), {
    form: { types: [1] },
    page: 1,
  });
  assert.deepEqual(
    parseSearchFilters(
      "?furniture=has_gas:required,bad:role,bad:required:extra,has_gas:preferred"
    ),
    {
      form: { roles: { has_gas: "preferred" } },
      page: 1,
    }
  );
});

test("a page-only URL restores the page", () => {
  assert.deepEqual(parseSearchFilters("?page=3"), { form: {}, page: 3 });
});

test("missing query keeps the full search defaults", () => {
  assert.equal(parseSearchFilters(""), null);
});

test("map view and bounds round-trip through the query string", () => {
  const bounds = { north: 25.06, south: 25.02, east: 121.58, west: 121.52 };
  const href = buildCriteriaHref({ ...baseCriteria, bounds }, "map");
  // URLSearchParams 會把逗號編成 %2C，解析時會還原。
  assert.match(
    decodeURIComponent(queryOf(href)),
    /bbox=121\.52000,25\.02000,121\.58000,25\.06000/
  );
  assert.match(queryOf(href), /view=map/);

  const parsed = parseSearchFilters(queryOf(href));
  assert.equal(parsed?.view, "map");
  assert.deepEqual(parsed?.bounds, bounds);
  assert.deepEqual(parsed?.form, {});
});

test("an inverted or out-of-range bbox is ignored", () => {
  assert.equal(parseSearchFilters("?bbox=121.6,25.1,121.5,25.0"), null);
  assert.equal(parseSearchFilters("?bbox=0,0,0,0"), null);
  assert.equal(parseSearchFilters("?bbox=121.5,25.0,121.6"), null);
});

test("map view survives a URL without filters", () => {
  assert.deepEqual(parseSearchFilters("?view=map"), { form: {}, page: 1, view: "map" });
});

test("return URL preserves keywords, unlimited rent, sorting, map and all filters", () => {
  const criteria: Criteria = { ...baseCriteria, keywords: ["可養貓,陽台", "採光"], sort_by: "updated_at_desc", districts: ["中山區"], rent_min: null, rent_max: null, renovation_tiers: ["standard"], page: 3 };
  const parsed = parseSearchFilters(queryOf(buildCriteriaHref(criteria, "map")))!;
  assert.deepEqual(parsed.form.keywords, criteria.keywords);
  assert.equal(parsed.form.sort_by, "updated_at_desc");
  assert.equal(parsed.form.rent_min, undefined);
  assert.equal(parsed.form.rent_max, undefined);
  assert.deepEqual(parsed.form.districts, ["中山區"]);
  assert.deepEqual(parsed.form.renovationTiers, ["standard"]);
  assert.equal(parsed.view, "map");
  assert.equal(parsed.page, 3);
});

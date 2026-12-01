import { test } from "vitest";
import assert from "node:assert/strict";
import {
  PAGE_SIZE,
  cityDistricts,
  fromCriteria,
  initialForm,
  nextRole,
  toCriteria,
} from "./search-form";

test("每頁筆數可被 1、2、3 欄整除（最後一排不留空格）", () => {
  assert.equal(PAGE_SIZE % 6, 0);
  assert.equal(toCriteria(initialForm, 1).page_size, PAGE_SIZE);
});

test("equipment role cycles through all three states", () => {
  assert.equal(nextRole(""), "preferred");
  assert.equal(nextRole("preferred"), "required");
  assert.equal(nextRole("required"), "");
});

test("no selected type means every kind is searched", () => {
  assert.deepEqual(toCriteria(initialForm, 1).rental_types, []);
});

test("room counts only apply when whole-floor listings are explicitly selected", () => {
  const rooms = { bedrooms: "2", living_rooms: "1", bathrooms: "1" };

  // 有勾整層住家（單選、搭配其他類型、全選）才送出格局。
  for (const types of [[1], [1, 2], [1, 2, 3, 4]]) {
    const criteria = toCriteria({ ...initialForm, ...rooms, types }, 1);
    assert.equal(criteria.bedrooms, 2);
    assert.equal(criteria.living_rooms, 1);
    assert.equal(criteria.bathrooms, 1);
  }

  // 預設什麼都沒勾（＝全部類型）或沒勾整層住家：不送出格局。
  for (const types of [[], [2, 3, 4]]) {
    const criteria = toCriteria({ ...initialForm, ...rooms, types }, 1);
    assert.equal(criteria.bedrooms, null);
    assert.equal(criteria.living_rooms, null);
    assert.equal(criteria.bathrooms, null);
  }
});

test("rent bounds round-trip between form and criteria", () => {
  const criteria = toCriteria(
    { ...initialForm, rent_min: "10000", rent_max: "20000" },
    1
  );
  assert.equal(criteria.rent_min, 10000);
  assert.equal(criteria.rent_max, 20000);

  const form = fromCriteria(criteria);
  assert.equal(form.rent_min, "10000");
  assert.equal(form.rent_max, "20000");
});

test("toCriteria keeps backend equipment keys", () => {
  const criteria = toCriteria(
    {
      ...initialForm,
      amenityRoles: {
        has_air_conditioner: "required",
        has_internet: "required",
        has_gas: "preferred",
      },
    },
    1
  );
  assert.deepEqual(criteria.amenities, [
    { label: "has_air_conditioner", role: "required" },
    { label: "has_internet", role: "required" },
    { label: "has_gas", role: "preferred" },
  ]);
});


test("city selection scopes the existing district API without mixing cities", () => {
  assert.equal(cityDistricts.台北市.length, 12);
  assert.equal(cityDistricts.新北市.length, 29);
  assert.equal(new Set([...cityDistricts.台北市, ...cityDistricts.新北市]).size, 41);
  assert.deepEqual(toCriteria({ ...initialForm, city: "新北市", districts: [] }, 1).districts, cityDistricts.新北市);
  assert.deepEqual(toCriteria({ ...initialForm, city: "新北市", districts: ["大安區", "板橋區", "烏來區"] }, 1).districts, ["板橋區", "烏來區"]);
  assert.deepEqual(toCriteria({ ...initialForm, city: "台北市", districts: ["板橋區"] }, 1).districts, cityDistricts.台北市);
});

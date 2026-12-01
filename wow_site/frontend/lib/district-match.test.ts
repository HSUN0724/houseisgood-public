import { test } from "vitest";
import assert from "node:assert/strict";
import { matchDistrict } from "./district-match";

const districts = ["中山區", "信義區", "大安區", "板橋區"];

test("matches an exact district name", () => {
  assert.equal(matchDistrict("信義區", districts), "信義區");
});

test("matches a district without the suffix", () => {
  assert.equal(matchDistrict("中山", districts), "中山區");
  assert.equal(matchDistrict(" 大安 ", districts), "大安區");
});

test("matches when the input is a full address", () => {
  assert.equal(matchDistrict("台北市信義區", districts), "信義區");
});

test("returns null when nothing matches or the list is empty", () => {
  assert.equal(matchDistrict("高雄", districts), null);
  assert.equal(matchDistrict("", districts), null);
  assert.equal(matchDistrict("中山", []), null);
});

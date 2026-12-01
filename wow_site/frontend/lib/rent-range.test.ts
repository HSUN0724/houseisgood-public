import { test } from "vitest";
import assert from "node:assert/strict";
import {
  SLIDER_MAX,
  digitsOf,
  formatRent,
  fromMaxSlider,
  fromMinSlider,
  matchedPreset,
  rentError,
  toSlider,
  withTypedMax,
} from "./rent-range";

test("collapsed field text covers every rent combination", () => {
  assert.equal(formatRent("", ""), "不限");
  assert.equal(formatRent("", "20000"), "20,000 元以下");
  assert.equal(formatRent("10000", ""), "10,000 元以上");
  assert.equal(formatRent("10000", "20000"), "10,000～20,000 元/月");
  assert.equal(formatRent("15000", "16000"), "15,000～16,000 元/月");
});

test("presets match only exact bounds", () => {
  assert.equal(matchedPreset("", "10000"), "1 萬以下");
  assert.equal(matchedPreset("10000", "15000"), "1～1.5 萬");
  assert.equal(matchedPreset("", ""), "不限");
  assert.equal(matchedPreset("9000", "10000"), null);
});

test("typed amounts keep digits only", () => {
  assert.equal(digitsOf("12,345 元"), "12345");
});

test("the range needs at least 1,000 between bounds", () => {
  assert.equal(rentError("20000", "10000"), "最低租金不可高於最高租金");
  assert.match(rentError("10000", "10500"), /1,000/);
  assert.equal(rentError("10000", "11000"), "");
  assert.equal(rentError("", ""), "");
  assert.equal(rentError("10000", ""), "");
});

test("thumbs stop 1,000 short of each other", () => {
  assert.equal(fromMinSlider(20000, 15000), "14000");
  assert.equal(fromMinSlider(14000, 15000), "14000");
  assert.equal(fromMaxSlider(10000, 15000), "16000");
  assert.equal(fromMaxSlider(16000, 15000), "16000");
});

test("slider ends mean unlimited and out-of-range values stay put", () => {  assert.equal(fromMinSlider(0, 20000), "");
  assert.equal(fromMaxSlider(SLIDER_MAX, 0), "");
  assert.equal(toSlider("", 0), 0);
  assert.equal(toSlider("", SLIDER_MAX), SLIDER_MAX);
  assert.equal(toSlider("80000", 0), SLIDER_MAX);
  assert.equal(toSlider("8500", 0), 9000);
});

test("a typed max drops an incompatible lower bound, clearing keeps it", () => {
  assert.deepEqual(withTypedMax("10000", "22000"), {
    min: "10000",
    max: "22000",
  });
  assert.deepEqual(withTypedMax("10000", "8000"), { min: "", max: "8000" });
  assert.deepEqual(withTypedMax("10000", ""), { min: "10000", max: "" });
  assert.deepEqual(withTypedMax("", "20000"), { min: "", max: "20000" });
});

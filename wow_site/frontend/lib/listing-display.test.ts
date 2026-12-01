import { describe, expect, it } from "vitest";
import {
  buildFeatureGroups,
  formatDistance,
  formatFloor,
  isFeatureVisible,
  perPingRent,
} from "./listing-display";
import type { Detail, Meta } from "./types";

const meta: Meta = {
  districts: [],
  rental_types: {},
  furniture: { bathtub: "浴缸", mirror: "鏡子" },
  amenities: {
    has_air_conditioner: "冷氣",
    has_bed: "床",
    cooking_allowed: "可開伙",
  },
};

function makeDetail(overrides: Partial<Detail> = {}): Detail {
  return {
    amenities: ["冷氣", "可開伙"],
    inferred: true,
    furniture_present: { bathtub: true, mirror: false },
    furniture_evidence: {
      bathtub: [
        { position: 3, confidence: 0.62 },
        { position: 1, confidence: 0.81 },
      ],
    },
    ...overrides,
  } as unknown as Detail;
}

describe("listing display helpers", () => {
  it("formats transit distance in meters", () => {
    expect(formatDistance(null)).toBe("尚未提供");
    expect(formatDistance(0)).toBe("0 公尺");
    expect(formatDistance(1250.4)).toBe("1,250 公尺");
  });

  it("formats floor without inventing a total", () => {
    expect(formatFloor(3, 5)).toBe("3/5 樓");
    expect(formatFloor(3, null)).toBe("3 樓");
    expect(formatFloor(null, 5)).toBe("尚未提供");
  });

  it("calculates per-ping rent only from valid values", () => {
    expect(perPingRent(32000, 25.4)).toBe(1260);
    expect(perPingRent(null, 25)).toBeNull();
    expect(perPingRent(32000, 0)).toBeNull();
  });

  it("groups listing and photo features with distinct states", () => {
    const groups = buildFeatureGroups(makeDetail(), meta);
    const byKey = Object.fromEntries(groups.map((group) => [group.key, group]));

    expect(byKey.features.items).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          name: "冷氣",
          source: "listing",
          status: "listed",
        }),
        expect.objectContaining({
          name: "浴缸",
          source: "photo",
          status: "detected",
          evidence: [
            { position: 1, confidence: 0.81 },
            { position: 3, confidence: 0.62 },
          ],
        }),
        expect.objectContaining({ name: "鏡子", status: "no_evidence" }),
        expect.objectContaining({ name: "床", status: "unlisted" }),
      ])
    );
    expect(byKey.rules.items).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ name: "可開伙", status: "listed" }),
      ])
    );
  });

  it("keeps every photo feature unknown until inference has run", () => {
    const groups = buildFeatureGroups(
      makeDetail({ inferred: false, furniture_evidence: {} }),
      meta
    );
    const photoItems = groups
      .flatMap((group) => group.items)
      .filter((item) => item.source === "photo");

    expect(photoItems).toHaveLength(2);
    expect(photoItems.every((item) => item.status === "not_analyzed")).toBe(true);
    expect(photoItems.every((item) => item.evidence.length === 0)).toBe(true);
  });

  it("still lists 591 amenities when meta fails to load", () => {
    const groups = buildFeatureGroups(makeDetail(), null);
    const names = groups.flatMap((group) => group.items.map((item) => item.name));

    expect(names).toEqual(expect.arrayContaining(["冷氣", "可開伙"]));
    expect(names).not.toContain("浴缸");
    expect(
      groups.flatMap((group) => group.items).filter(isFeatureVisible)
    ).toHaveLength(2);
  });
});

it("uses the same AI categories and confidence ordering for landlord and 591 listings", () => {
  const detail = makeDetail({ source: "landlord", confirmed_facilities: ["床"],
    furniture_present: { "浴缸": true, "冰箱": true, "衣櫃": true },
    furniture_evidence: {
      "浴缸": [{ position: 3, confidence: .6 }, { position: 1, confidence: .9 }],
      "冰箱": [{ position: 1, confidence: .8 }], "衣櫃": [{ position: 1, confidence: .8 }],
    },
  });
  const groups = buildFeatureGroups(detail, meta);
  const photo = groups.flatMap((group) => group.items).filter((item) => item.source === "photo");
  expect(photo.map((item) => item.key)).toEqual(["photo:bathtub", "photo:mirror"]);
  expect(photo[0].evidence.map((entry) => entry.position)).toEqual([1, 3]);
  expect(photo[1].status).toBe("no_evidence");
  expect(groups[0].items.find((item) => item.name === "床")?.source).toBe("listing");
  expect(detail.furniture_evidence?.["衣櫃"]).toHaveLength(1);
});

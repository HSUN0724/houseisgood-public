import { describe, expect, it } from "vitest";
import {
  NIMBY_CATEGORIES,
  nearbyNimby,
  nimbyCategoryOf,
  type NimbyCategoryKey,
  type NimbySite,
} from "./nimby";

const center = { lat: 25.03, lng: 121.54 };

function site(
  id: string,
  category: NimbyCategoryKey,
  lat: number,
  lng: number
): NimbySite {
  return {
    id,
    category,
    name: `site-${id}`,
    subtype: "測試",
    address: "",
    lat,
    lng,
  };
}

describe("nimby", () => {
  it("exposes every category the API can return", () => {
    expect(NIMBY_CATEGORIES.map((item) => item.key).sort()).toEqual([
      "fire_station",
      "funeral",
      "gas_station",
      "hospital",
      "incinerator",
      "religion",
      "waste",
    ]);
  });

  it("filters by radius, sorts by distance and labels the category", () => {
    const sites = [
      site("nimby-far", "gas_station", 25.05, 121.54),
      site("nimby-near", "funeral", 25.031, 121.54),
      site("nimby-mid", "fire_station", 25.03, 121.542),
    ];

    const items = nearbyNimby(center, 1000, sites);

    expect(items.map((item) => item.id)).toEqual([
      "nimby-near",
      "nimby-mid",
    ]);
    expect(items[0].type).toBe("殯葬設施");
    expect(items[0].detail).toBe("測試");
    expect(items[0].distance).toBeGreaterThan(100);
    expect(items.every((item) => item.distance <= 1000)).toBe(true);
  });

  it("includes farther sites when the radius grows", () => {
    const sites = [site("nimby-far", "incinerator", 25.05, 121.54)];
    expect(nearbyNimby(center, 1000, sites)).toHaveLength(0);
    expect(nearbyNimby(center, 5000, sites)).toHaveLength(1);
  });

  it("maps every category to a label", () => {
    expect(nimbyCategoryOf("gas_station").label).toBe("加油站/加氣站");
    expect(nimbyCategoryOf("funeral").label).toBe("殯葬設施");
    expect(nimbyCategoryOf("incinerator").label).toBe("焚化廠");
    expect(nimbyCategoryOf("waste").label).toBe("廢棄物處理場");
    expect(nimbyCategoryOf("fire_station").label).toBe("消防分隊");
    expect(nimbyCategoryOf("religion").label).toBe("宗教團體");
    expect(nimbyCategoryOf("hospital").label).toBe("醫院");
  });
});

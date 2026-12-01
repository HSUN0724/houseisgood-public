import { afterEach, describe, expect, it, vi } from "vitest";
import {
  DEFAULT_NEARBY_RADIUS,
  NEARBY_FIELDS,
  NEARBY_RADII,
  NEARBY_RESULT_LIMIT,
  buildNearbyRequest,
  categoryOf,
  googleMapsPlaceUrl,
  haversineMeters,
  radiusLabel,
  searchYouBikeStations,
  toFacilities,
} from "./nearby";

afterEach(() => {
  vi.unstubAllGlobals();
});

const center = { lat: 25.03, lng: 121.54 };

function place(
  id: string,
  lat: number | null,
  lng: number,
  name = `place-${id}`,
  type: string | null = "咖啡廳"
) {
  return {
    id,
    displayName: name,
    location: lat === null ? null : { lat: () => lat, lng: () => lng },
    primaryTypeDisplayName: type,
  };
}

describe("nearby helpers", () => {
  it("measures straight-line distance in meters", () => {
    const meters = haversineMeters(center, { lat: 25.031, lng: 121.54 });
    expect(meters).toBeGreaterThan(100);
    expect(meters).toBeLessThan(125);
  });

  it("keeps only coordinate fields and the cheapest usable request", () => {
    const request = buildNearbyRequest({
      center,
      radius: 1000,
      category: "restaurant",
    });

    expect(request.fields).toEqual([
      "id",
      "displayName",
      "location",
      "primaryTypeDisplayName",
    ]);
    expect(request.fields).not.toContain("rating");
    expect(request.fields).not.toContain("regularOpeningHours");
    expect(request.fields).not.toContain("photos");
    expect(request.maxResultCount).toBe(NEARBY_RESULT_LIMIT);
    expect(request.rankPreference).toBe("DISTANCE");
    expect(request.includedTypes).toEqual(["restaurant"]);
    expect(request.locationRestriction).toEqual({ center, radius: 1000 });
  });

  it("sorts by distance, drops places without coordinates and keeps five", () => {
    const places = [
      place("a", 25.032, 121.54),
      place("b", 25.03, 121.55),
      place("c", 25.031, 121.54),
      place("none", null, 0),
      place("d", 25.033, 121.54),
      place("e", 25.034, 121.54),
      place("f", 25.035, 121.54),
    ];

    const facilities = toFacilities(places, center);

    expect(facilities).toHaveLength(5);
    expect(facilities.map((item) => item.id)).toEqual([
      "c",
      "a",
      "d",
      "e",
      "f",
    ]);
    expect(facilities[0].name).toBe("place-c");
    expect(facilities[0].type).toBe("咖啡廳");
    expect(
      facilities.every((item, index) =>
        index === 0 ? true : item.distance >= facilities[index - 1].distance
      )
    ).toBe(true);
  });

  it("falls back when a place has no name or type", () => {
    const [facility] = toFacilities(
      [place("x", 25.031, 121.54, "", null)],
      center
    );
    expect(facility.name).toBe("未命名設施");
    expect(facility.type).toBeNull();
  });

  it("exposes the seven categories and three radii", () => {
    expect(categoryOf("restaurant")?.type).toBe("restaurant");
    expect(categoryOf("youbike")?.label).toBe("YouBike");
    expect(categoryOf(null)).toBeNull();
    expect(NEARBY_FIELDS).toHaveLength(4);
    expect(NEARBY_RADII).toEqual([500, 1000, 2000]);
    expect(DEFAULT_NEARBY_RADIUS).toBe(1000);
    expect(radiusLabel(1000)).toBe("1 公里");
    expect(radiusLabel(500)).toBe("500 公尺");
  });

  it("filters YouBike stations by radius, active state and distance", async () => {
    const fetchMock = vi.fn(async () => ({
      ok: true,
      json: async () => [
        {
          act: "1",
          sno: "1",
          sna: "YouBike2.0_好初站",
          latitude: 25.031,
          longitude: 121.54,
          available_rent_bikes: 3,
          available_return_bikes: 5,
          srcUpdateTime: "2026-11-03T09:30:52+08:00",
        },
        {
          act: "1",
          sno: "2",
          sna: "YouBike2.0E_太遠站",
          latitude: 25.03,
          longitude: 121.55,
          available_rent_bikes: 1,
          available_return_bikes: 2,
          srcUpdateTime: "2026-11-03T09:34:02+08:00",
        },
        {
          act: "0",
          sno: "3",
          sna: "YouBike2.0_停用站",
          latitude: 25.0305,
          longitude: 121.54,
          available_rent_bikes: 0,
          available_return_bikes: 0,
        },
        {
          act: "1",
          sno: "4",
          sna: "YouBike2.0_第二站",
          latitude: 25.032,
          longitude: 121.54,
          available_rent_bikes: 7,
          available_return_bikes: 1,
        },
      ],
    }));
    vi.stubGlobal("fetch", fetchMock);

    const facilities = await searchYouBikeStations(
      { center, radius: 1000, category: "youbike" },
      { force: true }
    );

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(facilities.map((item) => item.id)).toEqual([
      "youbike-1",
      "youbike-4",
    ]);
    expect(facilities[0].name).toBe("好初站");
    expect(facilities[0].type).toBe("YouBike");
    expect(facilities[0].detail).toBe("可借 3 · 可還 5");
    expect(facilities[0].updatedAt).toBe("2026-11-03T09:34:02+08:00");
    expect(facilities[0].distance).toBeLessThan(facilities[1].distance);
  });

  it("reuses the YouBike feed instead of downloading it again", async () => {
    const fetchMock = vi.fn(async () => ({
      ok: true,
      json: async () => [
        {
          act: "1",
          sno: "9",
          sna: "YouBike2.0_快取站",
          latitude: 25.031,
          longitude: 121.54,
          available_rent_bikes: 1,
          available_return_bikes: 1,
        },
      ],
    }));
    vi.stubGlobal("fetch", fetchMock);

    await searchYouBikeStations(
      { center, radius: 1000, category: "youbike" },
      { force: true }
    );
    await searchYouBikeStations({
      center,
      radius: 500,
      category: "youbike",
    });

    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("links Places by place ID and YouBike by coordinates", () => {
    const base = {
      type: "餐廳",
      latitude: 25.03,
      longitude: 121.54,
      distance: 100,
    };

    const restaurant = googleMapsPlaceUrl({
      ...base,
      id: "ChIJabc",
      name: "好初早餐",
    });
    expect(restaurant).toContain("api=1");
    expect(restaurant).toContain("query_place_id=ChIJabc");
    expect(restaurant).toContain(encodeURIComponent("好初早餐"));

    const bike = googleMapsPlaceUrl({
      ...base,
      id: "youbike-500101001",
      name: "快取站",
    });
    expect(bike).toContain("query=25.03%2C121.54");
    expect(bike).not.toContain("query_place_id");

    const nimby = googleMapsPlaceUrl({
      ...base,
      id: "nimby-gas_station-1",
      name: "龍安站",
    });
    expect(nimby).toContain("query=25.03%2C121.54");
    expect(nimby).not.toContain("query_place_id");
  });
});

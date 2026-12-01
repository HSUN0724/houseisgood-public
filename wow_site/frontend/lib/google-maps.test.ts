import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { locateListingAddress } from "./google-maps";

const { geocode, load } = vi.hoisted(() => ({ geocode: vi.fn(), load: vi.fn() }));
vi.mock("@googlemaps/js-api-loader", () => ({
  setOptions: vi.fn(),
  importLibrary: load,
}));
beforeEach(() => {
  vi.stubEnv("NEXT_PUBLIC_GOOGLE_MAPS_API_KEY", "mock-key");
  geocode.mockReset();
  load.mockReset().mockResolvedValue({ Geocoder: class { geocode = geocode; } });
});
afterEach(() => vi.unstubAllEnvs());

function result(type = "ROOFTOP", partial = false) {
  return { partial_match: partial, geometry: { location_type: type,
    location: { toJSON: () => ({ lat: 25.03, lng: 121.54 }) } } };
}

it.each(["ROOFTOP", "RANGE_INTERPOLATED"])("uses provider coordinates and marks interpolation (%s)", async (type) => {
  geocode.mockResolvedValue({ results: [result(type)] });
  expect(await locateListingAddress("台北市大安區測試路1號")).toEqual({
    latitude: 25.03, longitude: 121.54, approximate: type !== "ROOFTOP",
  });
  expect(load).toHaveBeenCalledWith("geocoding");
  expect(geocode).toHaveBeenCalledWith({ address: "台北市大安區測試路1號", componentRestrictions: { country: "TW" } });
});
it.each([
  { results: [] }, { results: [result("APPROXIMATE")] },
  { results: [result("GEOMETRIC_CENTER")] }, { results: [result("ROOFTOP", true)] },
])("rejects missing or uncertain address matches", async ({ results }) => {
  geocode.mockResolvedValue({ results });
  expect(await locateListingAddress("台北市測試路")).toBeNull();
});
it("keeps the existing fallback on service errors or missing key", async () => {
  geocode.mockRejectedValue(new Error("REQUEST_DENIED"));
  expect(await locateListingAddress("台北市測試路")).toBeNull();
  load.mockClear();
  vi.stubEnv("NEXT_PUBLIC_GOOGLE_MAPS_API_KEY", "");
  expect(await locateListingAddress("台北市測試路")).toBeNull();
  expect(load).not.toHaveBeenCalled();
});

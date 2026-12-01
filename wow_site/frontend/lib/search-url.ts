import type { Form, Role } from "@/lib/search-form";
import type { Criteria, FurnitureCondition, MapBounds } from "@/lib/types";

export const RENT_OPTIONS = [
  10000, 15000, 20000, 25000, 30000, 40000, 50000,
];

// 空 rental_types 與全選同義（後端不加 kind 條件），所以兩個都不寫進 URL。
const ALL_TYPES = [1, 2, 3, 4];
const RENOVATION_TIERS = ["basic", "standard", "premium"];
const LAST_SEARCH_KEY = "last-search-href";

export function rememberSearchHref(href: string) {
  if (typeof window === "undefined") return;
  window.sessionStorage.setItem(LAST_SEARCH_KEY, href);
}

export function loadSearchHref(): string {
  if (typeof window === "undefined") return "/search";
  return window.sessionStorage.getItem(LAST_SEARCH_KEY) || "/search";
}

export type QuickFilters = {
  districts: string[];
  rentMax: number | null;
  types: number[];
};

export type ParsedSearch = {
  form: Partial<Form>;
  page: number;
  /** 只有網址帶 `view=map`／`bbox` 時才有值。 */
  view?: "map";
  bounds?: MapBounds;
};

function hrefOf(params: URLSearchParams): string {
  const query = params.toString();
  return query ? `/search?${query}` : "/search";
}

function setNumber(params: URLSearchParams, key: string, value: number | null) {
  if (value !== null && Number.isFinite(value)) {
    params.set(key, String(value));
  }
}

function setList(
  params: URLSearchParams,
  key: string,
  values: (string | number)[]
) {
  if (values.length > 0) params.set(key, values.join(","));
}

function setRoles(
  params: URLSearchParams,
  key: string,
  roles: FurnitureCondition[]
) {
  if (roles.length > 0) {
    params.set(
      key,
      roles.map(({ label, role }) => `${label}:${role}`).join(",")
    );
  }
}

export function buildSearchHref(filters: QuickFilters): string {
  const params = new URLSearchParams();
  setList(params, "districts", filters.districts);
  if (filters.rentMax !== null && filters.rentMax > 0) {
    params.set("rent_max", String(filters.rentMax));
  }
  setList(params, "types", filters.types);
  return hrefOf(params);
}

export function buildCriteriaHref(
  criteria: Criteria,
  view?: "map" | null
): string {
  const params = new URLSearchParams();
  if (criteria.keywords?.length) params.set("keywords", JSON.stringify(criteria.keywords));
  if (criteria.sort_by) params.set("sort", criteria.sort_by);
  setList(params, "districts", criteria.districts);
  setNumber(params, "rent_min", criteria.rent_min);
  setNumber(params, "rent_max", criteria.rent_max);
  if (
    criteria.rental_types.length > 0 &&
    criteria.rental_types.length !== ALL_TYPES.length
  ) {
    setList(params, "types", criteria.rental_types);
  }
  setNumber(params, "bedrooms", criteria.bedrooms);
  setNumber(params, "living_rooms", criteria.living_rooms);
  setNumber(params, "bathrooms", criteria.bathrooms);
  setNumber(params, "area_min", criteria.area_min);
  setNumber(params, "area_max", criteria.area_max);
  setRoles(params, "furniture", criteria.furniture);
  setRoles(params, "amenities", criteria.amenities);
  setList(params, "renovation", criteria.renovation_tiers ?? []);
  if (criteria.bounds) {
    const { west, south, east, north } = criteria.bounds;
    params.set(
      "bbox",
      [west, south, east, north].map((value) => value.toFixed(5)).join(",")
    );
  }
  if (view === "map") params.set("view", "map");
  if (criteria.page > 1) params.set("page", String(criteria.page));
  return hrefOf(params);
}

function readBounds(params: URLSearchParams): MapBounds | null {
  const parts = (params.get("bbox") ?? "").split(",").map(Number);
  if (parts.length !== 4 || parts.some((value) => !Number.isFinite(value))) {
    return null;
  }
  const [west, south, east, north] = parts;
  if (north <= south || east <= west) return null;
  if (south < -90 || north > 90 || west < -180 || east > 180) return null;
  return { north, south, east, west };
}

function readNumber(params: URLSearchParams, key: string): number | null {
  const raw = params.get(key);
  if (raw === null || raw.trim() === "") return null;
  const value = Number(raw);
  return Number.isFinite(value) && value >= 0 ? Math.round(value) : null;
}

function readRoles(params: URLSearchParams, key: string): Record<string, Role> {
  const roles: Record<string, Role> = {};
  for (const item of (params.get(key) ?? "").split(",")) {
    const [label, role, extra] = item.split(":");
    if (!label || extra !== undefined) continue;
    if (role !== "required" && role !== "preferred") continue;
    if (!/^[a-z0-9_]+$/i.test(label)) continue;
    roles[label] = role;
  }
  return roles;
}

export function parseSearchFilters(search: string): ParsedSearch | null {
  const params = new URLSearchParams(search);
  let keywords: string[] = [];
  try {
    const value: unknown = JSON.parse(params.get("keywords") ?? "[]");
    if (Array.isArray(value)) keywords = value.filter((item): item is string => typeof item === "string");
  } catch { /* 無效的網址參數忽略即可。 */ }
  const sort = params.get("sort");
  const sort_by = sort === "relevance" || sort === "updated_at_desc" ? sort : undefined;
  const districts = Array.from(
    new Set(
      (params.get("districts") ?? "")
        .split(",")
        .map((item) => item.trim())
        .filter(Boolean)
    )
  );
  const rentMin = readNumber(params, "rent_min");
  const rentMax = readNumber(params, "rent_max");
  const types = Array.from(
    new Set(
      (params.get("types") ?? "")
        .split(",")
        .map((item) => Number(item.trim()))
        .filter((kind) => ALL_TYPES.includes(kind))
    )
  );
  const bedrooms = readNumber(params, "bedrooms");
  const livingRooms = readNumber(params, "living_rooms");
  const bathrooms = readNumber(params, "bathrooms");
  const areaMin = readNumber(params, "area_min");
  const areaMax = readNumber(params, "area_max");
  const furniture = readRoles(params, "furniture");
  const amenities = readRoles(params, "amenities");
  const renovationTiers = Array.from(
    new Set(
      (params.get("renovation") ?? "")
        .split(",")
        .map((item) => item.trim())
        .filter((tier) => RENOVATION_TIERS.includes(tier))
    )
  );
  const page = Math.max(1, readNumber(params, "page") ?? 1);
  const bounds = readBounds(params);
  const view = params.get("view") === "map" ? "map" : null;

  const hasFilters =
    keywords.length > 0 ||
    sort_by !== undefined ||
    districts.length > 0 ||
    rentMin !== null ||
    rentMax !== null ||
    types.length > 0 ||
    bedrooms !== null ||
    livingRooms !== null ||
    bathrooms !== null ||
    areaMin !== null ||
    areaMax !== null ||
    Object.keys(furniture).length > 0 ||
    Object.keys(amenities).length > 0 ||
    renovationTiers.length > 0 ||
    bounds !== null ||
    view !== null ||
    page > 1;

  if (!hasFilters) return null;

  return {
    page,
    ...(view ? { view } : {}),
    ...(bounds ? { bounds } : {}),
    form: {
      ...(keywords.length ? { keywords } : {}),
      ...(sort_by ? { sort_by } : {}),
      ...(districts.length > 0 ? { districts } : {}),
      ...(rentMin !== null ? { rent_min: String(rentMin) } : {}),
      ...(rentMax !== null ? { rent_max: String(rentMax) } : {}),
      ...(types.length > 0 ? { types } : {}),
      ...(bedrooms !== null ? { bedrooms: String(bedrooms) } : {}),
      ...(livingRooms !== null ? { living_rooms: String(livingRooms) } : {}),
      ...(bathrooms !== null ? { bathrooms: String(bathrooms) } : {}),
      ...(areaMin !== null ? { area_min: String(areaMin) } : {}),
      ...(areaMax !== null ? { area_max: String(areaMax) } : {}),
      ...(Object.keys(furniture).length > 0 ? { roles: furniture } : {}),
      ...(Object.keys(amenities).length > 0
        ? { amenityRoles: amenities }
        : {}),
      ...(renovationTiers.length > 0 ? { renovationTiers } : {}),
    },
  };
}

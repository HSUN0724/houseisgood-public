import type { Criteria } from "@/lib/types";

// 與首頁共用最新 main 的雙北行政區清單，保留表單原有字串陣列型別。
import { DISTRICTS_BY_CITY } from "@/lib/districts-by-city";
export const cityDistricts = {
  台北市: Array.from<string>(DISTRICTS_BY_CITY.台北市),
  新北市: Array.from<string>(DISTRICTS_BY_CITY.新北市),
};

// 搜尋結果的卡片是 `grid`：手機 1 欄、平板 2 欄（md）、桌機 3 欄（lg）。
// 每頁筆數若不能被欄數整除，最後一排右邊就會留下一格空白，所以固定用 18
// （可被 1、2、3 整除）。要調整時請保持是 6 的倍數。
export const PAGE_SIZE = 18;

export type Role = "" | "required" | "preferred";

export function nextRole(role: Role): Role {
  return role === "" ? "preferred" : role === "preferred" ? "required" : "";
}

export type Form = {
  keywords?: string[];
  sort_by?: Criteria["sort_by"];
  rent_min: string;
  rent_max: string;
  types: number[];
  districts: string[];
  city?: keyof typeof cityDistricts;
  bedrooms: string;
  living_rooms: string;
  bathrooms: string;
  area_min: string;
  area_max: string;
  roles: Record<string, Role>;
  amenityRoles: Record<string, Role>;
  renovationTiers: string[];
};

export const initialForm: Form = {
  rent_min: "",
  rent_max: "",
  // 空陣列＝全部類型；後端收到空清單不會加 kind 條件。
  types: [],
  districts: [],
  bedrooms: "",
  living_rooms: "",
  bathrooms: "",
  area_min: "",
  area_max: "",
  roles: {},
  amenityRoles: {},
  renovationTiers: [],
};

/** 整層住家的房屋類型代碼（`meta.rental_types` 的 key）。 */
export const WHOLE_FLOOR_TYPE = 1;

/**
 * 格局（房／廳／衛）只適用整層住家，要明確勾選「整層住家」才能設定；
 * 預設什麼都沒勾（＝全部類型）時不顯示，也不送出。
 */
export function roomFiltersApply(types: number[]): boolean {
  return types.includes(WHOLE_FLOOR_TYPE);
}

export function toCriteria(form: Form, page: number): Criteria {
  const number = (value: string) => (value === "" ? null : Number(value));
  const wholeFloor = roomFiltersApply(form.types);
  const conditions = (roles: Record<string, Role>) =>
    Object.entries(roles)
      .filter(([, role]) => role !== "")
      .map(([label, role]) => ({ label, role: role as "required" | "preferred" }));
  // 縣市不新增 API 參數；未選特定行政區時，以該市完整清單查詢。
  const cityOptions = form.city ? cityDistricts[form.city] : null;
  const districts = cityOptions ? form.districts.filter((district) => cityOptions.includes(district)) : form.districts;
  return {
    ...(form.keywords?.length ? { keywords: form.keywords } : {}),
    ...(form.sort_by ? { sort_by: form.sort_by } : {}),
    rent_min: number(form.rent_min),
    rent_max: number(form.rent_max),
    rental_types: form.types,
    districts: cityOptions && !districts.length ? cityOptions : districts,
    bedrooms: wholeFloor ? number(form.bedrooms) : null,
    living_rooms: wholeFloor ? number(form.living_rooms) : null,
    bathrooms: wholeFloor ? number(form.bathrooms) : null,
    area_min: number(form.area_min),
    area_max: number(form.area_max),
    furniture: conditions(form.roles),
    amenities: conditions(form.amenityRoles),
    renovation_tiers: form.renovationTiers,
    page,
    page_size: PAGE_SIZE,
  };
}

export function fromCriteria(criteria: Omit<Criteria, "page">): Form {
  const roles: Record<string, Role> = {};
  for (const item of criteria.furniture) roles[item.label] = item.role;
  const amenityRoles: Record<string, Role> = {};
  for (const item of criteria.amenities) amenityRoles[item.label] = item.role;
  return {
    ...(criteria.keywords?.length ? { keywords: criteria.keywords } : {}),
    ...(criteria.sort_by ? { sort_by: criteria.sort_by } : {}),
    rent_min: criteria.rent_min?.toString() ?? "",
    rent_max: criteria.rent_max?.toString() ?? "",
    types: criteria.rental_types,
    districts: criteria.districts,
    bedrooms: criteria.bedrooms?.toString() ?? "",
    living_rooms: criteria.living_rooms?.toString() ?? "",
    bathrooms: criteria.bathrooms?.toString() ?? "",
    area_min: criteria.area_min?.toString() ?? "",
    area_max: criteria.area_max?.toString() ?? "",
    roles,
    amenityRoles,
    renovationTiers: criteria.renovation_tiers ?? [],
  };
}

export function countRoles(roles: Record<string, Role>) {
  const values = Object.values(roles);
  return {
    required: values.filter((role) => role === "required").length,
    preferred: values.filter((role) => role === "preferred").length,
  };
}

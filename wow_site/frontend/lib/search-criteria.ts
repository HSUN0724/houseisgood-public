import type { Criteria } from "@/lib/types";

const APPLIED_CRITERIA_KEY = "applied-search-criteria";

export function hasActiveCriteria(
  criteria: Criteria | null,
): criteria is Criteria {
  if (!criteria) return false;
  return (
    criteria.rent_min !== null ||
    criteria.rent_max !== null ||
    criteria.rental_types.length > 0 ||
    criteria.districts.length > 0 ||
    criteria.bedrooms !== null ||
    criteria.living_rooms !== null ||
    criteria.bathrooms !== null ||
    criteria.area_min !== null ||
    criteria.area_max !== null ||
    criteria.furniture.length > 0 ||
    criteria.amenities.length > 0 ||
    (criteria.renovation_tiers?.length ?? 0) > 0 ||
    (criteria.keywords?.length ?? 0) > 0 ||
    Boolean(criteria.bounds)
  );
}

function isCriteria(value: unknown): value is Criteria {
  if (!value || typeof value !== "object") return false;
  const criteria = value as Partial<Criteria>;
  return (
    Array.isArray(criteria.rental_types) &&
    Array.isArray(criteria.districts) &&
    Array.isArray(criteria.furniture) &&
    Array.isArray(criteria.amenities) &&
    typeof criteria.page === "number" &&
    typeof criteria.page_size === "number"
  );
}

export function saveAppliedCriteria(criteria: Criteria) {
  if (typeof window === "undefined") return;
  try {
    if (hasActiveCriteria(criteria)) {
      window.sessionStorage.setItem(
        APPLIED_CRITERIA_KEY,
        JSON.stringify(criteria),
      );
    } else {
      window.sessionStorage.removeItem(APPLIED_CRITERIA_KEY);
    }
  } catch {
    // 瀏覽器停用儲存空間時，當前頁面的 Provider 狀態仍可正常使用。
  }
}

export function loadAppliedCriteria(): Criteria | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.sessionStorage.getItem(APPLIED_CRITERIA_KEY);
    if (!raw) return null;
    const value: unknown = JSON.parse(raw);
    return isCriteria(value) && hasActiveCriteria(value) ? value : null;
  } catch {
    return null;
  }
}

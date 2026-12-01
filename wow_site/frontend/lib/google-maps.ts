import { importLibrary, setOptions } from "@googlemaps/js-api-loader";

// AdvancedMarkerElement 需要 Map ID；DEMO_MAP_ID 只影響底圖樣式。
export const GOOGLE_MAPS_MAP_ID = "DEMO_MAP_ID";

let configured = false;

/**
 * setOptions() 只能呼叫一次（之後的呼叫會被 js-api-loader 忽略）。
 * 搜尋地圖與詳細頁共用同一組設定，避免兩邊各自呼叫時選項不一致。
 */
export function ensureGoogleMaps(): boolean {
  const key = process.env.NEXT_PUBLIC_GOOGLE_MAPS_API_KEY?.trim();
  if (!key) return false;
  if (!configured) {
    configured = true;
    setOptions({ key, v: "weekly", language: "zh-TW", region: "TW" });
  }
  return true;
}

/** 缺少儲存座標時才查詢地址；只供目前地圖顯示，不寫入房源資料。 */
export async function locateListingAddress(address: string) {
  if (!address.trim() || !ensureGoogleMaps()) return null;
  try {
    const { Geocoder } = await importLibrary("geocoding");
    const { results } = await new Geocoder().geocode({ address, componentRestrictions: { country: "TW" } });
    const result = results[0];
    if (!result || result.partial_match ||
      !["ROOFTOP", "RANGE_INTERPOLATED"].includes(result.geometry.location_type)) return null;
    const { lat, lng } = result.geometry.location.toJSON();
    if (!Number.isFinite(lat) || !Number.isFinite(lng) || Math.abs(lat) > 90 || Math.abs(lng) > 180) return null;
    return { latitude: lat, longitude: lng, approximate: result.geometry.location_type !== "ROOFTOP" };
  } catch {
    return null; // 無權限、無結果或服務失敗時保留原有地址連結。
  }
}

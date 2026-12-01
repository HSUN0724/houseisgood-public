import type { HouseDetail, HouseList, HouseQuery, MetaResponse } from "./types";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

/** 以相對路徑打後端；開發環境由 Vite proxy 轉發，不需 CORS。 */
async function request<T>(path: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(path, { signal });
  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") {
        message = body.detail;
      }
    } catch {
      // 非 JSON 回應，保留預設訊息。
    }
    throw new ApiError(res.status, message);
  }
  return res.json() as Promise<T>;
}

export function fetchHouseList(
  query: HouseQuery,
  signal?: AbortSignal,
): Promise<HouseList> {
  const params = new URLSearchParams();
  params.set("limit", String(query.limit));
  params.set("offset", String(query.offset));
  if (query.district) params.set("district", query.district);
  if (query.rent_min != null) params.set("rent_min", String(query.rent_min));
  if (query.rent_max != null) params.set("rent_max", String(query.rent_max));
  if (query.mrt) params.set("mrt", query.mrt);
  params.set("sort", query.sort);
  return request<HouseList>(`/api/houses?${params.toString()}`, signal);
}

export function fetchHouseDetail(
  houseId: string,
  signal?: AbortSignal,
): Promise<HouseDetail> {
  return request<HouseDetail>(
    `/api/houses/${encodeURIComponent(houseId)}`,
    signal,
  );
}

export function fetchMeta(signal?: AbortSignal): Promise<MetaResponse> {
  return request<MetaResponse>("/api/meta/districts", signal);
}

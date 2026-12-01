import { api } from "@/lib/api";

/** 品質項目的 key → 畫面名稱（與後端 `QUALITY_ITEMS` 一致）。 */
export const QUALITY_LABEL: Record<string, string> = {
  no_renovation: "無裝潢推估",
  no_inference: "無家具推論",
  no_image: "無照片",
  no_coord: "無座標",
  no_transit: "無交通距離",
};

export type QualityListing = {
  id: number;
  title: string | null;
  rent: number | null;
  address: string | null;
  district: string | null;
  source_url: string | null;
};

export type QualityList = {
  key: string;
  label: string;
  total: number;
  page: number;
  per_page: number;
  pages: number;
  items: QualityListing[];
};

export function qualityLabel(key: string): string {
  return QUALITY_LABEL[key] ?? key;
}

/** 某項品質問題的房源清單（上架中）；未知的 key 會回 404。 */
export async function fetchQualityList(
  key: string,
  page = 1,
  perPage = 50
): Promise<QualityList> {
  const params = new URLSearchParams({
    page: String(page),
    per_page: String(perPage),
  });
  return api<QualityList>(
    `/api/admin/dashboard/quality/${encodeURIComponent(key)}?${params}`
  );
}

/** 591 原始連結；缺的時候回 `null`（只接受 http/https）。 */
export function listingLink(item: { source_url: string | null }): string | null {
  const url = item.source_url?.trim();
  return url && /^https?:\/\//i.test(url) ? url : null;
}

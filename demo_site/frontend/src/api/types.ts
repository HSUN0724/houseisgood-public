export interface HouseImage {
  url: string;
  thumbnail_url: string;
  sort_order: number;
}

export interface HouseCard {
  house_id: string;
  title: string;
  rent: number;
  pattern_text: string;
  sqm_text: string;
  full_address: string;
  district: string | null;
  cover_image_url: string | null;
}

export interface HouseList {
  items: HouseCard[];
  total: number;
  limit: number;
  offset: number;
}

export interface HouseDetail {
  house_id: string;
  title: string;
  rent: number;
  kind: number;
  pattern_text: string;
  sqm_text: string;
  floor_text: string;
  full_address: string;
  pet_text: string;
  cook_text: string;
  rental_period: string;
  upload_text: string;
  identity_text: string | null;
  description: string;
  images: HouseImage[];
}

export type SortBy = "newest" | "rent_asc" | "rent_desc";

export interface CountingOption {
  value: string;
  count: number;
}

export interface MetaResponse {
  districts: CountingOption[];
  mrt_buckets: CountingOption[];
}

/** 列表查詢的 API 參數（與後端 HouseQuery 同名同語意）。 */
export interface HouseQuery {
  limit: number;
  offset: number;
  district?: string;
  rent_min?: number;
  rent_max?: number;
  mrt?: string;
  sort: SortBy;
}

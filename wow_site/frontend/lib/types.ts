export type Meta = {
  districts: string[];
  rental_types: Record<string, string>;
  furniture: Record<string, string>;
  amenities: Record<string, string>;
  renovation_tiers?: Record<string, string>;
  basic_item_keys?: string[];
};

export type FurnitureRole = "required" | "preferred";

export type FurnitureCondition = { label: string; role: FurnitureRole };

export type Criteria = {
  rent_min: number | null;
  rent_max: number | null;
  rental_types: number[];
  districts: string[];
  bedrooms: number | null;
  living_rooms: number | null;
  bathrooms: number | null;
  area_min: number | null;
  area_max: number | null;
  furniture: FurnitureCondition[];
  amenities: FurnitureCondition[];
  // 照片推估的裝潢等級；選填，舊的已存條件沒有這個欄位。
  renovation_tiers?: string[];
  keywords?: string[];
  updated_after?: string | null;
  updated_before?: string | null;
  sort_by?: "relevance" | "updated_at_desc";
  bounds?: MapBounds | null;
  page: number;
  page_size: number;
};

/** 地圖可視範圍；台北不跨 180 度經線，west < east。 */
export type MapBounds = {
  north: number;
  south: number;
  east: number;
  west: number;
};

/** 地圖標記：後端只回傳畫標記與預覽卡需要的欄位。 */
export type MapMarker = {
  id: number;
  latitude: number;
  longitude: number;
  rent: number;
  district: string;
  area_ping: number | null;
  rental_type: string | null;
  image_url: string | null;
  amenities: string[];
  approximate: boolean;
};

export type MapSearchResponse = {
  markers: MapMarker[];
  truncated: boolean;
};

export type RenovationInfo = {
  tier: "basic" | "standard" | "premium";
  label: string;
  confidence: number;
};

export type SavedCriteria = Omit<Criteria, "page" | "page_size">;

export type Card = {
  source?: "591" | "landlord";
  updated_at?: string | null;
  analysis_status?: "pending" | "done" | "failed" | null;
  id: number;
  title: string | null;
  rent: number;
  kind: number;
  rental_type: string | null;
  district: string;
  area_ping: number | null;
  bedrooms: number | null;
  living_rooms: number | null;
  bathrooms: number | null;
  floor: number | null;
  total_floor: number | null;
  mrt_distance_m: number | null;
  bus_distance_m?: number | null;
  image_url: string | null;
  image_count?: number;
  source_url: string | null;
  furniture: string[];
  amenities: string[];
  preferred_hits: number;
  preferred_total: number;
  preferred_matched: string[];
  inferred: boolean;
  renovation?: RenovationInfo | null;
  near_place_name?: string | null;
  near_place_distance_m?: number | null;
  near_place_approximate?: boolean;
  near_places?: {
    name: string;
    distance_m: number;
    approximate: boolean;
  }[];
  delisted?: boolean;
  rank?: RankInfo | null;
};

export type PriorityKey =
  | "elevator"
  | "bathrooms"
  | "parking"
  | "living_rooms"
  | "mrt_500"
  | "bus_500"
  | "area"
  | "bedrooms"
  | "high_floor"
  | "low_floor";

export type PriorityCondition = {
  key: PriorityKey;
  threshold?: number | null;
};

export type SearchPreferences = {
  version: 1;
  priorities: PriorityCondition[];
};

export type RankConditionStatus = "matched" | "not_matched" | "unknown" | "na";

export type BasicRankItem = {
  key: string;
  label: string;
  role: FurnitureRole;
  weight: number;
  status: RankConditionStatus;
  evidence: string;
};

export type BasicRank = {
  score: number;
  raw_score: number;
  max_score: number;
  selected_weight: number;
  matched_weight: number;
  coverage: number | null;
  items: BasicRankItem[];
};

export type PriorityRankItem = {
  rank: number;
  key: PriorityKey;
  label: string;
  weight: number;
  max_score: number;
  condition_score: number;
  requirement_fit: number | null;
  relative_advantage: number | null;
  status: RankConditionStatus;
  value: number | boolean | null;
  threshold: number | null;
  median: number | null;
  place_name?: string | null;
  evidence: string[];
};

export type PriorityRank = {
  score: number;
  raw_score: number;
  max_score: number;
  coverage: number;
  unknown_keys: PriorityKey[];
  na_keys: PriorityKey[];
  items: PriorityRankItem[];
};

export type RankInfo = {
  final_score: number;
  basic_score: number;
  priority_score: number;
  basic: BasicRank;
  priority: PriorityRank;
  unknown: PriorityKey[];
  coverage: number;
  reliable: boolean;
};

export type RankMeta = {
  enabled: boolean;
  total: number;
  candidate_total: number;
  medians: Record<string, number | null>;
  advantage_ranges: Record<string, number>;
  unknown_total: number;
};

export type Relaxation = {
  kind: "rent" | "district" | "rooms" | "furniture" | "renovation" | "keyword";
  description: string;
  criteria: Omit<Criteria, "page">;
};

export type SearchResponse = {
  items: Card[];
  total: number;
  page: number;
  page_size: number;
  relaxations: Relaxation[];
  rank_meta?: RankMeta | null;
};

export type Picture = {
  position: number;
  url: string | null;
};

export type FurnitureEvidence = {
  position: number;
  confidence: number;
};

export type InferenceInfo = {
  model: string;
  inferred_at: string | null;
  image_count: number;
};

export type RadarAxis = {
  key: string;
  label: string;
  value: number | null;
  score: number | null;
  better: "higher" | "lower";
};

export type RadarData = {
  cohort: {
    label: string;
    sample_size: number;
    fallback: boolean;
  };
  axes: RadarAxis[];
};

export type DimensionKey = "traffic" | "equipment" | "space" | "rent_burden";

export type HardCheckStatus = "pass" | "unknown" | "fail" | "na";

export type HardCheck = {
  key: string;
  label: string;
  status: HardCheckStatus;
  evidence: string;
  source: string;
};

export type PersonalScores = Record<DimensionKey, number | null>;

export type PersonalItem = Card & {
  scores: PersonalScores;
  quality: {
    score: number | null;
    parts: { space: number | null; equipment: number | null };
  };
  cohort: RadarData["cohort"] | null;
  hard: {
    status: "pass" | "unknown" | "fail" | "none";
    checks: HardCheck[];
  };
  rent_context: {
    per_ping: number | null;
    cohort_percentile: number | null;
  };
  confirm: string[];
};

export type PersonalCompareResponse = {
  items: PersonalItem[];
  common_dimensions: DimensionKey[];
  excluded_dimensions: {
    key: DimensionKey;
    label: string;
    reason: string;
    listing_ids: number[];
  }[];
  rent_summary: {
    min: number | null;
    median: number | null;
    max: number | null;
    mixed_types: boolean;
  };
  applied_criteria: SavedCriteria | null;
  rankable: boolean;
};

export type Detail = Card & {
  landlord_contact?: { name: string; phone: string; role: "landlord" | "agent"; hours: string | null } | null;
  listing_facilities?: string[];
  review_status?: "unconfirmed" | "confirmed" | "stale" | null;
  equipment_facilities?: string[];
  confirmed_facilities?: string[] | null;
  description: string | null;
  full_address: string | null;
  latitude: number | null;
  longitude: number | null;
  /** 座標只到巷弄／路段等級或未驗證，位置為推估值。 */
  approximate?: boolean;
  upload_date: string | null;
  rental_period?: string | null;
  deposit?: string | null;
  management_fee?: string | null;
  water_fee?: string | null;
  electricity_fee?: string | null;
  rent_includes?: string | null;
  service_fee?: string | null;
  parking_fee?: string | null;
  mrt_station: {
    station_key: string | null;
    name: string | null;
    distance_m: number | null;
  } | null;
  bus_stop: {
    stop_uid: string | null;
    name: string | null;
    distance_m: number | null;
  } | null;
  radar: RadarData | null;
  inferred: boolean;
  images: Picture[];
  furniture_present: Record<string, boolean>;
  furniture_evidence?: Record<string, FurnitureEvidence[]>;
  inference?: InferenceInfo | null;
};

export type RentComparison = {
  group_by?: "district" | "rental_type" | "equipment";
  districts?: string[];
  all_districts?: number;
  equipment?: string | null;
  equipment_label?: string | null;
  area_min?: number | null;
  area_max?: number | null;
  median_difference?: number | null;
  min_sample_count?: number;
  items: ((
    { district: string; rental_type?: never; equipment_status?: never } |
    { rental_type: string; district?: never; equipment_status?: never } |
    { equipment_status: "有設備證據" | "未確認有設備"; district?: never; rental_type?: string | null; p25: number | null; p75: number | null }
  ) & {
    median: number | null;
    count: number;
  })[];
  rental_types: string[];
  scope: string;
  note: string;
};

export type StoredMessage = {
  id: number;
  role: "user" | "assistant";
  content: string;
  cards: Card[];
  comparison: Card[] | null;
  rent_comparison?: RentComparison | null;
  relaxations: Relaxation[];
  cards_total?: number;
};

export type MoreCardsResult = {
  items: Card[];
  total: number;
  page: number;
  page_size: number;
};

export type Conversation = {
  id: number;
  title: string;
  updated_at: string;
};

export type ConversationDetail = {
  id: number;
  title: string;
  messages: StoredMessage[];
};

export type ConversationList = {
  items: Conversation[];
};

export type ChatResult = {
  conversation_id: number;
  title: string;
  messages: StoredMessage[];
};

export type AssistantEvent =
  | { type: "status"; step: string; label: string }
  | ({ type: "result" } & ChatResult)
  | { type: "error"; detail: string };

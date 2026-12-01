export type DataMode = "demo" | "crawler_export" | "database";
export type ScoreKind = "quality" | "personal_match";
export type RequirementKey =
  | "pet_friendly"
  | "cooking_allowed"
  | "balcony"
  | "elevator"
  | "air_conditioning"
  | "washing_machine"
  | "refrigerator"
  | "bed"
  | "wardrobe"
  | "parking";
export type EvidenceStatus =
  | "present"
  | "not_seen_in_photo"
  | "undetermined"
  | "not_applicable"
  | "service_failed";

export interface ScoreResult {
  kind: ScoreKind;
  status: "available" | "unavailable";
  total_score: number | null;
  grade: "poor" | "fair" | "good" | "excellent" | null;
}

export interface EvidenceItem {
  feature: string;
  status: EvidenceStatus;
  text_claim: string | null;
  photo_urls: string[];
  confidence: number | null;
  explanation: string | null;
}

export interface RentComparison {
  status: "available" | "insufficient_data" | "unavailable";
  listing_rent: number | null;
  median_rent: number | null;
  difference_from_median: number | null;
  sample_count: number | null;
  group_description: string | null;
  source_description: string | null;
}

export interface ListingRecommendation {
  listing_id: number;
  title: string | null;
  rent: number | null;
  location: string | null;
  address: string | null;
  property_type: string | null;
  layout_description: string | null;
  size_description: string | null;
  floor_description: string | null;
  identity_text: string | null;
  description: string | null;
  facilities: string[];
  pet_text: string | null;
  cook_text: string | null;
  rental_period: string | null;
  upload_text: string | null;
  source: string;
  source_url: string;
  image_urls: string[];
  score: ScoreResult | null;
  matched_requirements: RequirementKey[];
  unmet_requirements: RequirementKey[];
  unknown_requirements: RequirementKey[];
  reasons: string[];
  evidence: EvidenceItem[];
  rent_comparison: RentComparison | null;
}

export interface RecommendationResponse {
  score_kind: ScoreKind;
  data_mode: DataMode;
  items: ListingRecommendation[];
  total_count: number;
  selected_requirements: RequirementKey[];
  excluded_unmet_count: number;
  excluded_unknown_count: number;
  rent_filter_applied: boolean;
}

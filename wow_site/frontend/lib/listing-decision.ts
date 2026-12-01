import type { Detail, RadarAxis } from "./types";

const RULE_NAMES = new Set(["可開伙", "可養寵物"]);
const ADVANTAGE_KEYS = new Set(["area", "mrt", "amenities"]);
const CAUTION_KEYS = new Set(["area", "mrt", "amenities"]);
// 超過這個直線距離就不算「近捷運」，不列優點（500 公尺整仍算）。
const MRT_NEAR_M = 500;

export type DecisionLevel = "low" | "fair" | "high" | "unknown";

export type RentDecision = {
  level: DecisionLevel;
  label: string;
  detail: string;
  note: string;
};

export type Credibility = {
  level: "high" | "medium" | "low";
  label: string;
  reasons: string[];
};

export type ListingDecision = {
  rent: RentDecision;
  strengths: string[];
  cautions: string[];
  credibility: Credibility;
};

type LayoutFields = Pick<Detail, "bedrooms" | "living_rooms" | "bathrooms">;

export function formatAxisValue(axis: RadarAxis): string {
  if (axis.value === null) return "無資料";
  switch (axis.key) {
    case "rent":
      return `${Math.round(axis.value).toLocaleString()} 元/月`;
    case "area":
      return `${axis.value} 坪`;
    case "rent_per_ping":
      return `${Math.round(axis.value).toLocaleString()} 元/坪`;
    case "mrt":
      return `${Math.round(axis.value)} 公尺`;
    case "amenities":
      return `${axis.value} 項`;
    default:
      return axis.value.toLocaleString();
  }
}

export function formatLayout(detail: LayoutFields): string {
  const rooms = [detail.bedrooms, detail.living_rooms, detail.bathrooms];
  if (!rooms.some((value) => value !== null && value > 0)) return "尚未提供";
  return `${detail.bedrooms ?? "?"}房${detail.living_rooms ?? "?"}廳${
    detail.bathrooms ?? "?"
  }衛`;
}

export function formatDataDate(value: string | null): string {
  return value ? value.replaceAll("-", "/") : "尚未提供";
}

export function splitAmenities(names: string[]): {
  equipment: string[];
  rules: string[];
} {
  const equipment: string[] = [];
  const rules: string[] = [];
  for (const name of names) {
    (RULE_NAMES.has(name) ? rules : equipment).push(name);
  }
  return { equipment, rules };
}

function axisAdvantage(axis: RadarAxis): string | null {
  if (axis.score === null) return null;
  switch (axis.key) {
    case "area":
      return `坪數比 ${axis.score}% 同類大（${formatAxisValue(axis)}）`;
    case "mrt":
      return `捷運距離比 ${axis.score}% 同類近（${formatAxisValue(axis)}）`;
    case "amenities":
      return `設備數比 ${axis.score}% 同類多（${formatAxisValue(axis)}）`;
    default:
      return `${axis.label}優於 ${axis.score}% 同類`;
  }
}

function axisCaution(axis: RadarAxis): string | null {
  if (axis.score === null) return null;
  const worse = 100 - axis.score;
  switch (axis.key) {
    case "area":
      return `坪數比 ${worse}% 同類小（${formatAxisValue(axis)}）`;
    case "mrt":
      return `捷運距離比 ${worse}% 同類遠（${formatAxisValue(axis)}）`;
    case "amenities":
      return `設備數比 ${worse}% 同類少（${formatAxisValue(axis)}）`;
    default:
      return `${axis.label}低於 ${worse}% 同類`;
  }
}

function rentDecision(detail: Detail): RentDecision {
  const axes = detail.radar?.axes ?? [];
  const rentAxis = axes.find((axis) => axis.key === "rent");
  const perPing = axes.find((axis) => axis.key === "rent_per_ping")?.value ?? null;
  const rent = Number.isFinite(detail.rent) && detail.rent > 0 ? detail.rent : null;

  if (!detail.radar || !rentAxis || rentAxis.score === null) {
    return {
      level: "unknown",
      label: "資料不足",
      detail: "缺少同類租金比較，無法判斷是否合理。",
      note: detail.radar
        ? `比較範圍：${detail.radar.cohort.label}，共 ${detail.radar.cohort.sample_size.toLocaleString()} 間${
            detail.radar.cohort.fallback ? "（已放寬）" : ""
          }。`
        : "尚未建立同類比較。",
    };
  }

  const score = rentAxis.score;
  const level: DecisionLevel =
    score >= 67 ? "low" : score <= 33 ? "high" : "fair";
  const label = level === "low" ? "偏低" : level === "high" ? "偏高" : "合理";
  const compare =
    level === "low"
      ? `租金比 ${score}% 的同類低`
      : level === "high"
        ? `租金比 ${100 - score}% 的同類高`
        : "與同類中位數相近";
  const perPingText =
    perPing !== null && perPing > 0
      ? `（約 ${Math.round(perPing).toLocaleString()} 元/坪）`
      : "";
  const rentText =
    rent === null ? "租金尚未提供" : `${rent.toLocaleString()} 元/月`;

  return {
    level,
    label,
    detail: `${rentText}${perPingText}，${compare}。`,
    note: `比較範圍：${detail.radar.cohort.label}，共 ${detail.radar.cohort.sample_size.toLocaleString()} 間${
      detail.radar.cohort.fallback ? "（已放寬）" : ""
    }。`,
  };
}

export function buildDecision(detail: Detail): ListingDecision {
  const isLandlord = detail.source === "landlord";
  const axes = detail.radar?.axes ?? [];
  const area =
    detail.area_ping !== null && detail.area_ping > 0 ? detail.area_ping : null;
  const mrt =
    detail.mrt_distance_m !== null && detail.mrt_distance_m >= 0
      ? detail.mrt_distance_m
      : null;
  const imageCount = detail.image_count ?? detail.images.length;
  const { equipment: listedEquipment } = splitAmenities(detail.amenities);
  const equipment = isLandlord
    ? detail.confirmed_facilities ?? detail.listing_facilities ?? []
    : listedEquipment;

  const strengths: string[] = [];
  const used = new Set<string>();
  const ranked = [...axes]
    .filter((axis) => ADVANTAGE_KEYS.has(axis.key))
    .sort((left, right) => (right.score ?? 0) - (left.score ?? 0));
  for (const axis of ranked) {
    if (axis.score === null || axis.score < 60) continue;
    if (axis.key === "mrt" && (mrt === null || mrt > MRT_NEAR_M)) continue;
    const text = axisAdvantage(axis);
    if (!text) continue;
    strengths.push(text);
    used.add(axis.key);
    if (strengths.length >= 2) break;
  }
  if (
    strengths.length < 3 &&
    mrt !== null &&
    mrt <= MRT_NEAR_M &&
    !used.has("mrt")
  ) {
    strengths.push(`捷運距離 ${mrt.toLocaleString()} 公尺`);
    used.add("mrt");
  }
  if (strengths.length < 3 && equipment.length >= 8 && !used.has("amenities")) {
    strengths.push(`${isLandlord ? "房東提供" : "591 標示"} ${equipment.length} 項設備`);
    used.add("amenities");
  }
  if (strengths.length < 3 && detail.amenities.includes("可養寵物")) {
    strengths.push("可養寵物");
  }
  if (strengths.length < 3 && detail.amenities.includes("可開伙")) {
    strengths.push("可開伙");
  }

  const cautions: string[] = [];
  const weak = [...axes]
    .filter((axis) => CAUTION_KEYS.has(axis.key))
    .sort((left, right) => (left.score ?? 100) - (right.score ?? 100));
  for (const axis of weak) {
    if (axis.score === null || axis.score > 33) continue;
    const text = axisCaution(axis);
    if (!text) continue;
    cautions.push(text);
    if (cautions.length >= 2) break;
  }

  if (!detail.radar) {
    cautions.push("同類比較資料不足");
  } else if (detail.radar.cohort.fallback) {
    cautions.push("同類樣本較少，已放寬比較範圍");
  }
  if (area === null) cautions.push("尚未提供坪數");
  if (detail.kind === 1 && formatLayout(detail) === "尚未提供") {
    cautions.push("尚未提供房廳衛格局");
  }
  if (mrt === null) {
    cautions.push("尚未提供捷運距離，無法判斷交通便利度");
  } else if (
    mrt > MRT_NEAR_M &&
    !cautions.some((item) => item.includes("捷運"))
  ) {
    cautions.push(`距捷運 ${mrt.toLocaleString()} 公尺，交通便利性需確認`);
  }
  if (imageCount === 0) {
    cautions.push("沒有照片可核對屋況");
  } else if (!detail.inferred) {
    cautions.push("照片尚未完成影像辨識");
  }
  if (!detail.description) cautions.push("尚未提供房屋描述");
  if (!isLandlord && !detail.source_url) cautions.push("尚未提供原始刊登連結");

  const reasons = [
    isLandlord ? "房東提供的刊登資料" : "591 結構化刊登資料",
    detail.upload_date
      ? `${isLandlord ? "房東" : "591"} 刊登日期 ${formatDataDate(detail.upload_date)}`
      : `${isLandlord ? "房東" : "591"} 刊登日期尚未提供`,
    detail.inferred
      ? "AI 照片標記完成（並非 100% 正確）"
      : imageCount > 0
        ? "照片辨識未完成"
        : "沒有照片",
    detail.radar
      ? `同類樣本 ${detail.radar.cohort.sample_size.toLocaleString()} 間${
          detail.radar.cohort.fallback ? "（已放寬）" : ""
        }`
      : "同類比較尚未建立",
  ];
  const level =
    detail.inferred &&
    detail.radar &&
    !detail.radar.cohort.fallback &&
    mrt !== null
      ? "high"
      : imageCount === 0 && !detail.radar
        ? "low"
        : "medium";

  return {
    rent: rentDecision(detail),
    strengths: strengths.slice(0, 3),
    cautions: cautions.slice(0, 5),
    credibility: {
      level,
      label: level === "high" ? "高" : level === "low" ? "低" : "中",
      reasons,
    },
  };
}

import { PRIORITY_OPTIONS, priorityShare, priorityThreshold } from "@/lib/search-rank";
import type { RankOverlap } from "@/lib/rank-overlaps";
import { roomFiltersApply } from "@/lib/search-form";
import type { Criteria, Meta, SearchPreferences } from "@/lib/types";

function BadgeList({
  items,
  tone,
}: {
  items: string[];
  tone: "required" | "preferred" | "priority";
}) {
  if (items.length === 0) {
    return <p className="mt-1 text-xs text-slate-400 dark:text-slate-500">未設定</p>;
  }
  const className =
    tone === "required"
      ? "bg-amber-50 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300"
      : tone === "preferred"
        ? "bg-emerald-50 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300"
        : "bg-slate-100 text-slate-700 dark:bg-white/10 dark:text-slate-300";
  return (
    <div className="mt-1.5 flex flex-wrap gap-1">
      {items.slice(0, 3).map((item, index) => (
        <span
          key={`${tone}-${index}-${item}`}
          className={`rounded-md px-1.5 py-0.5 text-[11px] font-medium ${className}`}
        >
          {item}
        </span>
      ))}
      {items.length > 3 && (
        <span className={`rounded-md px-1.5 py-0.5 text-[11px] font-medium ${className}`}>
          +{items.length - 3} 項
        </span>
      )}
    </div>
  );
}

export function SearchSummary({
  meta,
  criteria,
  preferences,
  overlaps,
}: {
  meta: Meta | null;
  criteria: Criteria;
  preferences: SearchPreferences;
  overlaps: RankOverlap[];
}) {
  const allKinds = meta ? Object.keys(meta.rental_types).map(Number) : [1, 2, 3, 4];
  const showTypes =
    criteria.rental_types.length > 0 &&
    criteria.rental_types.length < allKinds.length;
  const typeLabels = showTypes
    ? criteria.rental_types.map(
        (kind) => meta?.rental_types[String(kind)] ?? `${kind}`
      )
    : [];
  const rooms = [
    criteria.bedrooms !== null ? `至少 ${criteria.bedrooms} 房` : null,
    criteria.living_rooms !== null ? `至少 ${criteria.living_rooms} 廳` : null,
    criteria.bathrooms !== null ? `至少 ${criteria.bathrooms} 衛` : null,
  ].filter((item): item is string => item !== null);
  const roomFilterApplies = roomFiltersApply(criteria.rental_types);

  const rentText =
    criteria.rent_min !== null && criteria.rent_max !== null
      ? `月租 ${criteria.rent_min.toLocaleString()}–${criteria.rent_max.toLocaleString()}`
      : criteria.rent_min !== null
        ? `月租 ≥ ${criteria.rent_min.toLocaleString()}`
        : criteria.rent_max !== null
          ? `月租 ≤ ${criteria.rent_max.toLocaleString()}`
          : null;

  const required = [
    rentText,
    criteria.districts.length > 0 ? criteria.districts.join("、") : null,
    typeLabels.length > 0 ? typeLabels.join("、") : null,
    roomFilterApplies && rooms.length > 0 ? rooms.join("／") : null,
    criteria.area_min !== null ? `坪數 ≥ ${criteria.area_min}` : null,
    criteria.area_max !== null ? `坪數 ≤ ${criteria.area_max}` : null,
    ...criteria.amenities
      .filter((item) => item.role === "required")
      .map((item) => meta?.amenities[item.label] ?? item.label),
    ...criteria.furniture
      .filter((item) => item.role === "required")
      .map((item) => meta?.furniture[item.label] ?? item.label),
    (criteria.renovation_tiers ?? []).length > 0
      ? (criteria.renovation_tiers ?? [])
          .map((tier) => meta?.renovation_tiers?.[tier] ?? tier)
          .join("、")
      : null,
    ...(criteria.keywords ?? []),
  ].filter((item): item is string => item !== null);
  const preferred = [
    ...criteria.amenities
      .filter((item) => item.role === "preferred")
      .map((item) => meta?.amenities[item.label] ?? item.label),
    ...criteria.furniture
      .filter((item) => item.role === "preferred")
      .map((item) => meta?.furniture[item.label] ?? item.label),
  ];
  const priority = preferences.priorities.map((condition, index) => {
    const option = PRIORITY_OPTIONS.find((item) => item.key === condition.key);
    const threshold =
      option?.kind === "boolean"
        ? null
        : priorityThreshold(condition, criteria);
    const share =
      preferences.priorities.length > 0
        ? Math.round(priorityShare(preferences.priorities.length, index) * 100)
        : null;
    const thresholdLabel =
      threshold === null
        ? ""
        : option?.kind === "distance"
          ? ` ≤ ${threshold} m`
          : option?.kind === "area"
            ? ` ${option.thresholdLabels?.[threshold] ?? threshold}`
            : ` ≥ ${threshold}`;
    return `${option?.label ?? condition.key}${thresholdLabel}${
      share !== null ? ` · ${share}%` : ""
    }`;
  });
  const warnings = overlaps.filter((item) => item.severity === "warning");
  const hasConditions =
    required.length > 0 || preferred.length > 0 || priority.length > 0;

  return (
    <section className="card p-4 sm:p-5" aria-label="目前搜尋偏好摘要">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h2 className="section-title">目前搜尋偏好</h2>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            以下是已套用的搜尋條件與已選的生活優先。
          </p>
        </div>
        <a
          href="#search-form"
          className="text-xs font-medium text-emerald-700 hover:underline dark:text-emerald-400"
        >
          修改條件 →
        </a>
      </div>

      {!hasConditions ? (
        <p className="mt-3 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-600 dark:border-night-border dark:bg-white/5 dark:text-slate-300">
          目前沒有套用篩選條件，維持預設排序。
        </p>
      ) : (
        <div className="mt-3 grid gap-3 sm:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-3 dark:border-night-border dark:bg-white/5">
            <p className="text-xs font-semibold text-amber-800 dark:text-amber-300">
              必要條件
            </p>
            <BadgeList items={required} tone="required" />
          </div>
          <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-3 dark:border-night-border dark:bg-white/5">
            <p className="text-xs font-semibold text-emerald-800 dark:text-emerald-300">
              加分偏好
            </p>
            <BadgeList items={preferred} tone="preferred" />
          </div>
          <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-3 dark:border-night-border dark:bg-white/5">
            <p className="text-xs font-semibold text-slate-700 dark:text-slate-200">
              生活優先
            </p>
            <BadgeList items={priority} tone="priority" />
            {preferences.priorities.some(
              (condition) =>
                condition.key === "mrt_500" || condition.key === "bus_500"
            ) && (
              <p className="mt-1 text-[11px] leading-5 text-slate-500 dark:text-slate-400">
                交通距離為直線距離，非步行距離。
              </p>
            )}
          </div>
        </div>
      )}

      {warnings.length > 0 && (
        <div
          aria-label="重疊設定"
          className="mt-3 rounded-xl border border-amber-200 bg-amber-50/60 p-3 text-xs leading-5 text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="font-semibold">重疊提醒 {warnings.length} 項</p>
            <a
              href="#ranking"
              className="font-medium text-emerald-700 hover:underline dark:text-emerald-400"
            >
              查看與處理 →
            </a>
          </div>
          <ul className="mt-1.5 space-y-1">
            {warnings.map((item) => (
              <li key={item.id}>・{item.title}</li>
            ))}
          </ul>
        </div>
      )}

      {preferences.priorities.length === 0 && hasConditions && (
        <p className="mt-3 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs leading-5 text-slate-600 dark:border-night-border dark:bg-white/5 dark:text-slate-300">
          目前只依設備符合程度排序，篩選不夠詳細；加入生活優先偏好可以更精準。
        </p>
      )}
    </section>
  );
}

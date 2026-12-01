import type { Card, RankConditionStatus } from "@/lib/types";

const STATUS_LABELS: Record<RankConditionStatus, string> = {
  matched: "符合",
  not_matched: "未符合",
  unknown: "資料不足",
  na: "不適用",
};

function StatusBadge({ status }: { status: RankConditionStatus }) {
  const className =
    status === "matched"
      ? "bg-emerald-50 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300"
      : status === "unknown"
        ? "bg-amber-50 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300"
        : status === "na"
          ? "bg-slate-100 text-slate-600 dark:bg-white/10 dark:text-slate-300"
          : "bg-rose-50 text-rose-700 dark:bg-rose-500/10 dark:text-rose-300";
  return (
    <span className={`rounded-md px-1.5 py-0.5 text-[11px] font-medium ${className}`}>
      {STATUS_LABELS[status]}
    </span>
  );
}

export function MatchDetails({ card }: { card: Card }) {
  const rank = card.rank;
  if (!rank || typeof rank !== "object") {
    return (
      <p className="text-sm text-slate-600 dark:text-slate-300">
        這間房屋目前沒有個人化排名資料。
      </p>
    );
  }
  const priorityItems = rank.priority?.items ?? [];
  const basicItems = rank.basic?.items ?? [];
  const unknown = rank.unknown ?? [];
  const finalScore = Number(rank.final_score ?? 0);
  const basicScore = Number(rank.basic_score ?? 0);
  const priorityScore = Number(rank.priority_score ?? 0);
  const coverage = Number(rank.coverage ?? 0);

  return (
    <div className="space-y-4 text-sm">
      <div className="grid gap-2 sm:grid-cols-3">
        {[
          ["推薦總分", finalScore, 100],
          ["設備符合程度", basicScore, 40],
          ["生活優先偏好", priorityScore, 60],
        ].map(([label, value, max]) => (
          <div
            key={String(label)}
            className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-night-border dark:bg-white/5"
          >
            <p className="text-[11px] text-slate-500 dark:text-slate-400">{label}</p>
            <p className="mt-1 text-lg font-semibold tabular-nums text-slate-900 dark:text-slate-100">
              {Number(value).toFixed(2)}
              <span className="ml-1 text-xs font-normal text-slate-500 dark:text-slate-400">
                / {max}
              </span>
            </p>
          </div>
        ))}
      </div>

      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-semibold text-slate-900 dark:text-slate-100">
            生活優先偏好
          </h3>
          <span className="text-[11px] text-slate-500 dark:text-slate-400">
            {priorityItems.length > 0
              ? `資料完整度 ${Math.round(coverage * 100)}%`
              : "生活優先偏好未設定"}
          </span>
        </div>
        {priorityItems.length > 0 && (
          <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
            資料完整度只代表已知條件比例，不代表排名區分力。
          </p>
        )}
        {priorityItems.length === 0 ? (
          <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
            尚未設定生活優先偏好，這次只依設備符合程度排序。
          </p>
        ) : (
          <ol className="mt-2 space-y-2">
            {priorityItems.map((item) => (
              <li
                key={item.key}
                className="rounded-xl border border-slate-200 px-3 py-2 dark:border-night-border"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-medium text-slate-800 dark:text-slate-100">
                    {item.rank}. {item.label}
                    {item.threshold !== null &&
                    (item.key === "mrt_500" || item.key === "bus_500")
                      ? `（≤ ${item.threshold} m）`
                      : item.threshold !== null &&
                          (item.key === "bedrooms" ||
                            item.key === "bathrooms" ||
                            item.key === "living_rooms" ||
                            item.key === "high_floor")
                        ? `（至少 ${item.threshold} ${
                            item.key === "bedrooms"
                              ? "房"
                              : item.key === "bathrooms"
                                ? "間"
                                : item.key === "living_rooms"
                                  ? "廳"
                                  : "樓"
                          }）`
                        : ""}
                  </p>
                  <span className="text-xs tabular-nums text-slate-600 dark:text-slate-300">
                    {item.condition_score.toFixed(2)} / {item.max_score.toFixed(2)}
                  </span>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-500 dark:text-slate-400">
                  <span>權重 {Math.round(item.weight * 100)}%</span>
                  <StatusBadge status={item.status} />
                  {item.place_name && <span>最近站點 {item.place_name}</span>}
                  {item.requirement_fit !== null && (
                    <span>門檻符合 {Math.round(item.requirement_fit * 100)}%</span>
                  )}
                  {item.relative_advantage !== null && (
                    <span>相對優勢 {Math.round(item.relative_advantage * 100)}%</span>
                  )}
                </div>
                <p className="mt-1 text-[11px] leading-5 text-slate-500 dark:text-slate-400">
                  {item.evidence.join("；")}
                </p>
              </li>
            ))}
          </ol>
        )}
      </div>

      <div>
        <h3 className="font-semibold text-slate-900 dark:text-slate-100">
          設備符合程度（加分項目）
        </h3>
        {basicItems.length === 0 ? (
          <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
            沒有設定加分設備；設備符合程度為 0/40。
          </p>
        ) : (
          <ul className="mt-2 space-y-2">
            {basicItems.map((item) => (
              <li
                key={item.key}
                className="rounded-xl border border-slate-200 px-3 py-2 dark:border-night-border"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-medium text-slate-800 dark:text-slate-100">
                    {item.label}
                  </p>
                  <span className="text-xs text-slate-600 dark:text-slate-300">
                    權重 {item.weight.toFixed(1)} 分
                  </span>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-500 dark:text-slate-400">
                  <StatusBadge status={item.status} />
                  <span>{item.evidence}</span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      {unknown.length > 0 && (
        <p className="rounded-xl border border-amber-200 bg-amber-50/60 px-3 py-2 text-xs leading-5 text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
          未知優先條件：
          {unknown
            .map((key) => priorityItems.find((item) => item.key === key)?.label ?? key)
            .join("、")}
          。這些項目以該項 50% 計分，不代表房屋一定沒有。
        </p>
      )}
    </div>
  );
}

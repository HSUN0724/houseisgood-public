import {
  FRESHNESS_TONE,
  formatTimestamp,
  thresholdGroups,
  thresholdHint,
  type FreshnessItem,
} from "@/lib/admin-dashboard";

/**
 * 各批次流程「最後一次執行」的清單。
 *
 * 這是儀表板最重要的一塊：591 同步停掉時網站還能用，只是資料慢慢變舊，
 * 不容易被發現。這裡把「幾小時前」放大顯示，過期就變紅。
 *
 * 小時數直接用後端算好的 `age_hours`，不在前端重算，避免兩邊對「現在」
 * 的認定不同而顯示不一致。狀態只用右側徽章的**文字＋顏色**表達，沒有圓點。
 *
 * 每一列的門檻不同（同步鏈 24／36、模型批次 72／168），又不適合塞進 tooltip
 * ——滑鼠要對準、手機點不出來。所以改成清單下方的小字，由回應實際的門檻
 * 自動分組產生。
 */
export function FreshnessList({ items }: { items: FreshnessItem[] }) {
  const groups = thresholdGroups(items);

  return (
    <>
      <ul className="divide-y divide-slate-100 dark:divide-night-border">
        {items.map((item) => {
          const tone = FRESHNESS_TONE[item.status];
          const ageText =
            item.age_hours === null
              ? "從未執行"
              : `${Math.floor(item.age_hours)} 小時前`;

          return (
            <li
              key={item.key}
              className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2.5 text-sm"
            >
              <span className="w-32 shrink-0 text-slate-700 dark:text-slate-200">
                {item.label}
              </span>
              <span className="tabular-nums text-slate-500 dark:text-slate-400">
                {formatTimestamp(item.last_at)}
              </span>
              <span className="font-medium tabular-nums text-slate-900 dark:text-slate-100">
                {ageText}
              </span>
              <span
                className={`ml-auto rounded-full px-2 py-0.5 text-xs font-medium ${tone.badge}`}
              >
                {tone.label}
              </span>
            </li>
          );
        })}
      </ul>

      <p className="mt-2 space-y-0.5 text-xs leading-relaxed text-slate-400 dark:text-slate-500">
        <span className="block font-medium">注意／過期門檻</span>
        {groups.map((group) => (
          <span
            key={`${group.warn_hours}/${group.stale_hours}`}
            className="block"
          >
            {thresholdHint(group)}
          </span>
        ))}
      </p>
    </>
  );
}

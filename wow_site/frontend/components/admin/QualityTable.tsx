import Link from "next/link";

import { formatNumber, percent, type QualityItem } from "@/lib/admin-dashboard";

/**
 * 上架中房源缺少各項資料的筆數。
 *
 * 長條以「佔上架中的比例」呈現，但比例很低（多半不到 10%），所以長條寬度
 * 另外放大：滿格代表 10%，否則全部都會是看不可見的 1px。
 */
const FULL_BAR_PERCENT = 10;

export function QualityTable({
  items,
  total,
}: {
  items: QualityItem[];
  total: number;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-xs text-slate-500 dark:text-slate-400">
            <th scope="col" className="py-1 font-medium">
              缺少的資料
            </th>
            <th scope="col" className="py-1 text-right font-medium">
              筆數
            </th>
            <th scope="col" className="py-1 text-right font-medium">
              比例
            </th>
            <th scope="col" className="py-1 pl-3 font-medium">
              <span className="sr-only">相對長度</span>
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 dark:divide-night-border">
          {items.map((item) => {
            const ratio = total > 0 ? (item.count / total) * 100 : 0;
            const width = Math.min(100, (ratio / FULL_BAR_PERCENT) * 100);
            return (
              <tr key={item.key}>
                <th
                  scope="row"
                  className="py-2 text-left font-normal text-slate-700 dark:text-slate-200"
                >
                  {item.label}
                </th>
                <td className="py-2 text-right tabular-nums">
                  <Link
                    href={`/admin/quality/${item.key}`}
                    className="text-emerald-700 hover:underline dark:text-emerald-400"
                  >
                    {formatNumber(item.count)}
                  </Link>
                </td>
                <td className="py-2 text-right tabular-nums text-slate-500 dark:text-slate-400">
                  {percent(item.count, total)}
                </td>
                <td className="w-24 py-2 pl-3">
                  <span className="block h-1.5 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-white/10">
                    <span
                      className="block h-full rounded-full bg-amber-400 dark:bg-amber-500"
                      style={{ width: `${width}%` }}
                    />
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

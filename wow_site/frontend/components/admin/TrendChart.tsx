"use client";

import { polylinePoints, trendStats } from "@/lib/admin-dashboard";

export type TrendSeries = {
  label: string;
  /** Tailwind 的 stroke 顏色（例如 `stroke-emerald-600`）。 */
  color: string;
  values: number[];
};

/**
 * 每日趨勢折線圖。
 *
 * 只用 SVG 畫線，座標軸文字放在 SVG 外面（HTML），這樣 `viewBox` 拉伸時
 * 文字不會跟著變形。沒有引入圖表套件——專案裡原本就只有手寫的圖表。
 */
export function TrendChart({
  title,
  dates,
  series,
  unit = "",
}: {
  title: string;
  dates: string[];
  series: TrendSeries[];
  unit?: string;
}) {
  const max = Math.max(
    0,
    ...series.map((item) => trendStats(item.values).max)
  );
  const yMax = max > 0 ? max : 1;
  const first = dates[0] ?? "";
  const last = dates[dates.length - 1] ?? "";

  return (
    <figure className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <figcaption className="text-sm font-medium text-slate-700 dark:text-slate-200">
          {title}
        </figcaption>
        <ul className="flex flex-wrap gap-3 text-xs text-slate-500 dark:text-slate-400">
          {series.map((item) => (
            <li key={item.label} className="flex items-center gap-1">
              <span
                aria-hidden="true"
                className={`inline-block h-0.5 w-4 ${item.color.replace(
                  "stroke-",
                  "bg-"
                )}`}
              />
              {item.label}：{trendStats(item.values).total.toLocaleString("zh-TW")}
              {unit}
            </li>
          ))}
        </ul>
      </div>

      <div className="relative">
        <div className="flex items-start justify-between text-[11px] text-slate-400">
          <span>
            {yMax.toLocaleString("zh-TW")}
            {unit}
          </span>
          <span>0</span>
        </div>

        <svg
          role="img"
          aria-label={`${title}：${series
            .map(
              (item) =>
                `${item.label}合計 ${trendStats(item.values).total}${unit}`
            )
            .join("，")}`}
          viewBox="0 0 600 120"
          preserveAspectRatio="none"
          className="h-28 w-full"
        >
          <line
            x1="0"
            y1="119"
            x2="600"
            y2="119"
            className="stroke-slate-200 dark:stroke-night-border"
            strokeWidth="1"
          />
          {series.map((item) => (
            <polyline
              key={item.label}
              points={polylinePoints(item.values, yMax)}
              fill="none"
              strokeWidth="2"
              vectorEffect="non-scaling-stroke"
              strokeLinejoin="round"
              strokeLinecap="round"
              className={item.color}
            />
          ))}
        </svg>

        <div className="flex justify-between text-[11px] text-slate-400">
          <span>{first.slice(5)}</span>
          <span>{last.slice(5)}</span>
        </div>
      </div>
    </figure>
  );
}

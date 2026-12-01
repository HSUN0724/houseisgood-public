"use client";

import { Fragment, useState } from "react";
import type { RentComparison } from "@/lib/types";

export function RentMedianChart({ data }: { data: RentComparison }) {
  const [active, setActive] = useState<string | null>(null);
  const byRentalType = data.group_by === "rental_type";
  const byEquipment = data.group_by === "equipment";
  const title = byEquipment ? `${data.equipment_label}租金中位數` : byRentalType ? "不同房型租金中位數" : "各行政區租金中位數";
  const rows = data.items.map((item) => ({ ...item, label: item.equipment_status === "有設備證據" ? "確認有設備" : item.equipment_status ?? item.rental_type ?? item.district ?? "" }));
  const minSample = byEquipment ? (data.min_sample_count ?? 1) : 1;
  const items = rows
    .filter((item) => item.count >= minSample && item.median !== null && Number.isFinite(item.median) && item.median > 0)
    .sort((a, b) => a.median! - b.median!);
  const missing = rows.filter((item) => !items.includes(item));
  const max = Math.max(1, ...items.map((item) => item.median!));
  const amount = (value: number) => value.toLocaleString("zh-TW");

  return (
    <figure className="card space-y-3 p-4 text-sm" aria-label={`${title}長條圖`}>
      <figcaption className="font-semibold">{title}（元／月）</figcaption>
      {byRentalType && <p className="text-xs text-slate-500 dark:text-slate-400">行政區：{data.districts?.length === (data.all_districts ?? 12) ? "全雙北" : data.districts?.join("、")}</p>}
      {!byEquipment && <p className="text-xs text-slate-500 dark:text-slate-400">房型：{data.rental_types.join("、")}</p>}
      {byEquipment && (
        <div className="flex flex-wrap gap-4 text-xs">
          <span><span className="mr-1 inline-block h-3 w-3 rounded bg-emerald-600" />確認有設備</span>
          <span><span className="mr-1 inline-block h-3 w-3 rounded bg-emerald-300" />未確認有設備</span>
        </div>
      )}
      {items.length === 0 && (
        <p>{byEquipment && rows.some((item) => item.count > 0) ? "樣本不足，暫時無法比較。" : "目前查無符合統計範圍的租金資料。"}</p>
      )}
      {(items.length > 0 || byEquipment) && (
        <div className={byRentalType ? "overflow-x-auto pt-8" : ""}>
          <div className={byRentalType ? "relative pl-16" : ""}>
            {byRentalType && (
              <div aria-label="Y 軸：租金中位數（元／月）" className="pointer-events-none absolute bottom-14 left-0 top-6 flex w-full flex-col justify-between text-xs text-slate-500">
                {[max, max / 2, 0].map((value) => (
                  <div key={value} className="flex items-center gap-2"><span className="w-14 shrink-0 text-right">{amount(value)}</span><span className="flex-1 border-t border-slate-200 dark:border-slate-700" /></div>
                ))}
              </div>
            )}
            <div
              aria-label={byRentalType ? "X 軸：房型" : undefined}
              className={byRentalType ? "relative grid h-72 gap-3" : "space-y-2"}
              style={byRentalType ? { gridTemplateColumns: `repeat(${items.length}, minmax(5.5rem, 1fr))` } : undefined}
            >
              {(byEquipment ? rows : items).map((item, index) => {
                const key = `${item.rental_type ?? ""}:${item.label}`;
                const available = items.includes(item);
                const emptyLabel = item.count === 0 ? "無資料" : item.count < minSample ? "樣本不足" : "無可用租金";
                return (
                <Fragment key={key}>
                {byEquipment && item.rental_type && (index === 0 || rows[index - 1].rental_type !== item.rental_type) && (
                  <p className="pt-3 font-medium">{item.rental_type}</p>
                )}
                <div
                  tabIndex={0}
                  aria-label={`${byEquipment && item.rental_type ? `${item.rental_type}，` : ""}${item.label}：${available ? `月租金中位數 ${amount(item.median!)} 元，樣本 ${item.count} 筆` : `${emptyLabel}（${item.count} 間）`}`}
                  className={byRentalType ? "relative grid grid-rows-[1.5rem_minmax(0,1fr)_2rem_1.5rem] rounded text-center focus-visible:outline-emerald-600" : `relative grid ${byEquipment ? "grid-cols-[7rem_minmax(0,1fr)_5rem]" : "grid-cols-[3.5rem_minmax(0,1fr)_5rem]"} items-center gap-2 rounded focus-visible:outline-emerald-600`}
                  onMouseEnter={() => setActive(key)}
                  onMouseLeave={() => setActive(null)}
                  onFocus={() => setActive(key)}
                  onBlur={() => setActive(null)}
                >
                  <span className={byRentalType ? "order-3 self-end" : ""}>{item.label}</span>
                  {available ? <>
                  <div className={byRentalType ? "order-2 mx-auto flex h-full w-10 items-end rounded bg-emerald-50 dark:bg-emerald-950" : "h-6 rounded bg-emerald-50 dark:bg-emerald-950"}>
                    <div className={`h-full w-full rounded ${byEquipment && item.equipment_status === "未確認有設備" ? "bg-emerald-300 dark:bg-emerald-800" : "bg-emerald-600 dark:bg-emerald-500"}`} style={byRentalType ? { height: `${(item.median! / max) * 100}%` } : { width: `${(item.median! / max) * 100}%` }} />
                  </div>
                  <span className={byRentalType ? "order-1 tabular-nums" : "text-right tabular-nums"}>{amount(item.median!)}</span>
                  </> : <span className="col-span-2 text-slate-500 dark:text-slate-400">{emptyLabel}（{amount(item.count)} 間）</span>}
                  {byRentalType && <span className="order-4 self-end text-xs text-slate-500 dark:text-slate-400">樣本 {amount(item.count)} 筆</span>}
                  {byEquipment && available && (
                    <span className="col-span-3 text-xs text-slate-500 dark:text-slate-400">
                      {amount(item.count)} 間房源
                    </span>
                  )}
                  {active === key && available && (
                    <div role="tooltip" className={`pointer-events-none absolute z-10 w-max max-w-48 rounded-lg bg-emerald-900 px-3 py-2 text-xs text-white shadow-lg ${byRentalType ? "right-1/2 top-0 translate-x-1/2" : "bottom-full right-0 mb-1"}`}>
                      {item.label}：{amount(item.median!)} 元／月，樣本 {amount(item.count)} 筆
                    </div>
                  )}
                </div>
                </Fragment>
                );
              })}
            </div>
          </div>
        </div>
      )}
      {!byEquipment && missing.length > 0 && (byRentalType || items.length > 0) && (
        <p className="text-xs">查無資料：{missing.map((item) => (byRentalType || byEquipment) ? `${item.label}（樣本 ${amount(item.count)} 筆）` : item.label).join("、")}，未繪製長條。</p>
      )}
      {byEquipment ? (
        <p className="text-xs text-slate-500 dark:text-slate-400">未確認有設備不代表實際沒有；租金也會受到行政區、房型、坪數及屋齡影響。{data.min_sample_count ? `每組至少 ${data.min_sample_count} 間才呈現比較。` : ""}</p>
      ) : (
        <>
          <p className="text-xs text-slate-500 dark:text-slate-400">{data.scope}</p>
          {data.note && <p className="text-xs text-amber-700 dark:text-amber-300">{data.note}</p>}
        </>
      )}
    </figure>
  );
}

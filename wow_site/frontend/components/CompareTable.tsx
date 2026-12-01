"use client";

import Image from "next/image";
import Link from "next/link";
import { Fragment, useId, useState } from "react";
import { FeatureState } from "@/components/FeatureState";
import {
  buildSections,
  buildSummary,
  formatMetric,
  hasMixedRentalTypes,
  houseLabel,
  rowDiffers,
  type Cell,
  type CompareRow,
} from "@/lib/compare-model";
import type { Card } from "@/lib/types";

type CompareTableProps = {
  items: Card[];
  furniture: Record<string, string>;
  amenities?: Record<string, string>;
  variant?: "page" | "embedded";
  onRemove?: (item: Card) => void;
  /** 有給時「查看詳情」改成開 popup，不換頁；沒給就連到詳情頁。 */
  onOpenDetail?: (item: Card) => void;
};

function SummaryIcon({ kind }: { kind: "rent" | "area" | "mrt" }) {
  const common = {
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.8,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    className: "h-5 w-5",
    "aria-hidden": true,
  };

  if (kind === "rent") {
    return (
      <svg {...common}>
        <path d="M20.6 13.4 13.4 20.6a2 2 0 0 1-2.8 0L3 13V4h9l8.6 8.6a2 2 0 0 1 0 2.8Z" />
        <circle cx="7.5" cy="7.5" r="1.5" />
      </svg>
    );
  }

  if (kind === "area") {
    return (
      <svg {...common}>
        <rect x="8" y="8" width="8" height="8" rx="1.5" />
        <path d="M8 3H3v5M16 3h5v5M8 21H3v-5M16 21h5v-5" />
      </svg>
    );
  }

  return (
    <svg {...common}>
      <rect x="5" y="3" width="14" height="14" rx="3" />
      <path d="M5 11h14M9 17l-2 4M15 17l2 4" />
      <circle cx="8.5" cy="14" r="0.8" fill="currentColor" stroke="none" />
      <circle cx="15.5" cy="14" r="0.8" fill="currentColor" stroke="none" />
    </svg>
  );
}

export function CompareTable({
  items,
  furniture,
  amenities = {},
  variant = "embedded",
  onRemove,
  onOpenDetail,
}: CompareTableProps) {
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const [overrides, setOverrides] = useState<Record<string, boolean>>({});
  const [differencesOnly, setDifferencesOnly] = useState(false);

  const sections = buildSections(items, furniture, amenities);
  const visibleSections = sections
    .map((section) => ({
      ...section,
      rows: differencesOnly
        ? section.rows.filter((row) => rowDiffers(items, row))
        : section.rows,
    }))
    .filter((section) => section.rows.length > 0);
  const totalRows = sections.reduce((sum, section) => sum + section.rows.length, 0);
  const visibleRows = visibleSections.reduce(
    (sum, section) => sum + section.rows.length,
    0
  );
  const hiddenRows = totalRows - visibleRows;
  const summary = variant === "page" ? buildSummary(items) : [];

  if (items.length === 0) {
    return (
      <p className="text-sm text-slate-500 dark:text-slate-400">
        尚無可比較的房屋。
      </p>
    );
  }

  const openByDefault = (key: string) =>
    variant === "page" ? key === "basic" : true;

  const isOpen = (key: string) => overrides[key] ?? openByDefault(key);

  const toggleSection = (key: string) => {
    setOverrides((previous) => ({
      ...previous,
      [key]: !(previous[key] ?? openByDefault(key)),
    }));
  };

  const bestId = (row: CompareRow): number | null => {
    if (!row.numeric || !row.best || items.length < 2) return null;
    if (row.sameTypeOnly && hasMixedRentalTypes(items)) return null;
    const entries = items
      .map((item) => ({ id: item.id, value: row.numeric?.(item) ?? null }))
      .filter((entry): entry is { id: number; value: number } => entry.value !== null);
    if (entries.length < 2) return null;
    const values = entries.map((entry) => entry.value);
    const target =
      row.best === "min" ? Math.min(...values) : Math.max(...values);
    const winners = entries.filter((entry) => entry.value === target);
    return winners.length === 1 ? winners[0].id : null;
  };

  const headerCell = (stickyLeft: boolean) =>
    [
      "bg-slate-50 p-3 align-top dark:bg-night-soft",
      stickyLeft ? "sticky left-0 z-30" : "z-20",
    ]
      .filter(Boolean)
      .join(" ");

  const bodyHeadClass = (stripe: string) =>
    `sticky left-0 z-10 p-3 text-left text-xs font-medium text-slate-500 dark:text-slate-400 ${stripe}`;

  const bodyCellClass = (stripe: string, highlighted: boolean) =>
    `p-3 ${variant === "page" ? "text-center align-middle" : ""} ${stripe} ${
      highlighted
        ? "font-semibold text-slate-900 dark:text-slate-100"
        : "text-slate-700 dark:text-slate-300"
    }`;

  const stripeFor = (index: number) =>
    index % 2 === 0
      ? "bg-white dark:bg-night-card"
      : "bg-slate-50/70 dark:bg-night-soft";

  return (
    <div className="space-y-4">
      {variant === "page" && (
        <>
          <div className="grid gap-3 sm:grid-cols-3">
            {summary.map((metric) => (
              <div key={metric.key} className="card p-4">
                <div className="flex items-center gap-2">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-emerald-50 text-emerald-700 ring-1 ring-emerald-100 dark:bg-emerald-500/15 dark:text-emerald-300 dark:ring-emerald-500/20">
                    <SummaryIcon kind={metric.key} />
                  </span>
                  <p className="min-w-0 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                    {metric.label}
                  </p>
                </div>
                <p className="mt-2 text-xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
                  {formatMetric(metric.key, metric.value)}
                </p>
                {metric.value === null ? (
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                    所選房屋都缺少這項資料
                  </p>
                ) : (
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                    {metric.winners.map((item) => houseLabel(item, items)).join("、")}
                    {metric.winners.length > 1 ? "（同值）" : ""}
                    {metric.missing > 0 ? `；另有 ${metric.missing} 間無有效資料` : ""}
                  </p>
                )}
              </div>
            ))}
          </div>
          {hasMixedRentalTypes(items) && (
            <p className="rounded-xl bg-slate-50 px-4 py-3 text-xs text-slate-600 ring-1 ring-slate-200 dark:bg-white/5 dark:text-slate-300 dark:ring-night-border">
              目前比較包含不同租屋類型，租金與坪數的比較基準不同，請依需求判斷。
            </p>
          )}
        </>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2">
        <label className="inline-flex min-h-10 cursor-pointer items-center gap-2 text-sm text-slate-700 dark:text-slate-200">
          <input
            type="checkbox"
            checked={differencesOnly}
            onChange={(event) => setDifferencesOnly(event.target.checked)}
            className="h-4 w-4 rounded border-slate-300 accent-emerald-700 dark:border-night-border"
          />
          只看差異
        </label>
        {differencesOnly && hiddenRows > 0 && (
          <span className="text-xs text-slate-500 dark:text-slate-400">
            已隱藏 {hiddenRows} 項相同資料
          </span>
        )}
      </div>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className={`${variant === "page" ? "w-full table-fixed" : "min-w-full"} text-sm`}
            style={variant === "page" ? { minWidth: 128 + items.length * 240 } : undefined}>
            {variant === "page" && <colgroup>
              <col style={{ width: 128 }} />
              {items.map(item => <col key={item.id} style={{ width: `calc((100% - 128px) / ${items.length})` }} />)}
            </colgroup>}
            <caption className="sr-only">房屋比較表</caption>
            <thead>
              <tr className="border-b border-slate-200 dark:border-night-border">
                <th
                  scope="col"
                  className={`${headerCell(true)} min-w-20 text-left text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400`}
                >
                  項目
                </th>
                {items.map((item) => {
                  const label = houseLabel(item, items);
                  return (
                    <th
                      key={item.id}
                      scope="col"
                      className={`${headerCell(false)} min-w-0 border-l border-slate-100 ${variant === "page" ? "text-center" : "text-left"} dark:border-white/10`}
                    >
                      {item.image_url && (
                        <Image
                          src={item.image_url}
                          alt=""
                          width={160}
                          height={120}
                          loading="lazy"
                          className={`${variant === "page" ? "mx-auto" : ""} mb-2 aspect-[4/3] w-40 max-w-full rounded-lg object-cover`}
                        />
                      )}
                      <span className="block break-words font-semibold text-slate-900 line-clamp-2 dark:text-slate-100">
                        {label}
                      </span>
                      <span className="mt-1 block text-xs font-medium text-slate-600 dark:text-slate-300">
                        月租 {item.rent.toLocaleString("zh-TW")} 元
                      </span>
                      <span className={`mt-2 flex items-center gap-2 ${variant === "page" ? "justify-center" : ""}`}>
                        {onOpenDetail ? (
                          <button
                            type="button"
                            onClick={() => onOpenDetail(item)}
                            aria-label={`查看 ${label} 的詳情`}
                            className="text-xs font-medium text-emerald-700 hover:underline dark:text-emerald-400"
                          >
                            查看詳情
                          </button>
                        ) : (
                          <Link
                            href={`/listing/${item.id}`}
                            className="text-xs font-medium text-emerald-700 hover:underline dark:text-emerald-400"
                          >
                            查看詳情
                          </Link>
                        )}
                        {onRemove && (
                          <button
                            type="button"
                            onClick={() => onRemove(item)}
                            aria-label={`從比較移除 ${label}`}
                            className={`${variant === "page" ? "" : "ml-auto"} inline-flex h-10 w-10 items-center justify-center rounded-lg text-slate-400 transition hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-500/10 dark:hover:text-rose-300`}
                          >
                            <svg
                              viewBox="0 0 24 24"
                              fill="none"
                              stroke="currentColor"
                              strokeWidth={2}
                              className="h-4 w-4"
                              aria-hidden="true"
                            >
                              <path d="M6 6l12 12M18 6L6 18" strokeLinecap="round" />
                            </svg>
                          </button>
                        )}
                      </span>
                    </th>
                  );
                })}
              </tr>
            </thead>

            {visibleSections.map((section) => {
              const open = isOpen(section.key);
              return (
                <Fragment key={section.key}>
                  <tbody>
                    <tr>
                      <th
                        colSpan={items.length + 1}
                        scope="colgroup"
                        className="border-y border-slate-200 bg-slate-100/80 p-0 text-left dark:border-night-border dark:bg-white/5"
                      >
                        <button
                          type="button"
                          onClick={() => toggleSection(section.key)}
                          aria-expanded={open}
                          aria-controls={`${uid}-${section.key}`}
                          className="flex min-h-11 w-full items-center gap-2 px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-200/60 dark:text-slate-200 dark:hover:bg-white/10"
                        >
                          <svg
                            viewBox="0 0 24 24"
                            fill="none"
                            stroke="currentColor"
                            strokeWidth={2}
                            className={`h-4 w-4 shrink-0 transition-transform ${
                              open ? "rotate-90" : ""
                            }`}
                            aria-hidden="true"
                          >
                            <path d="M9 6l6 6-6 6" strokeLinecap="round" strokeLinejoin="round" />
                          </svg>
                          <span>{section.label}</span>
                          <span className="ml-auto text-xs font-normal text-slate-500 dark:text-slate-400">
                            {section.rows.length} 項
                          </span>
                        </button>
                      </th>
                    </tr>
                  </tbody>
                  <tbody id={`${uid}-${section.key}`}>
                    {open && section.note && (
                      <tr>
                        <td
                          colSpan={items.length + 1}
                          className="bg-slate-50/70 px-3 py-2 text-xs text-slate-500 dark:bg-night-soft dark:text-slate-400"
                        >
                          {section.note}
                        </td>
                      </tr>
                    )}
                    {open &&
                      section.rows.map((row, index) => {
                        const winner = bestId(row);
                        const stripe = stripeFor(index);
                        return (
                          <tr
                            key={row.key}
                            className="compare-row border-b border-slate-100 last:border-0 dark:border-white/10"
                          >
                            <th scope="row" className={bodyHeadClass(stripe)}>
                              {row.label}
                            </th>
                            {items.map((item) => {
                              const cell: Cell = row.cell(item);
                              const highlighted = winner === item.id;
                              return (
                                <td
                                  key={item.id}
                                  className={`${bodyCellClass(stripe, highlighted)} border-l border-slate-100 dark:border-white/10`}
                                >
                                  <span className={`inline-flex flex-wrap items-center gap-1.5 ${variant === "page" ? "justify-center" : ""}`}>
                                    {cell.state ? (
                                      <FeatureState state={cell.state} source={cell.source}>
                                        {cell.text}
                                      </FeatureState>
                                    ) : (
                                      <span
                                        className={
                                          cell.raw === "unknown"
                                            ? "text-slate-400 dark:text-slate-500"
                                            : ""
                                        }
                                      >
                                        {cell.text}
                                      </span>
                                    )}
                                    {highlighted && (
                                      <span className="badge bg-slate-100 text-slate-600 dark:bg-white/10 dark:text-slate-300">
                                        最低
                                      </span>
                                    )}
                                  </span>
                                </td>
                              );
                            })}
                          </tr>
                        );
                      })}
                  </tbody>
                </Fragment>
              );
            })}

            {visibleSections.length === 0 && (
              <tbody>
                <tr>
                  <td
                    colSpan={items.length + 1}
                    className="p-6 text-center text-sm text-slate-500 dark:text-slate-400"
                  >
                    所選房屋在此資料中沒有差異。
                  </td>
                </tr>
              </tbody>
            )}
          </table>
        </div>
      </div>
    </div>
  );
}

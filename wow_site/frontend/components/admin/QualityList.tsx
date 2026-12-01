"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";

import { formatNumber } from "@/lib/admin-dashboard";
import {
  fetchQualityList,
  listingLink,
  qualityLabel,
  type QualityList as QualityListData,
} from "@/lib/admin-quality";

/**
 * 某一項資料品質問題的房源清單。
 *
 * 只列上架中的房源，分母與儀表板的品質表一致；每列都附 591 原始連結，
 * 方便直接去看來源頁。
 */
export function QualityList({ listKey }: { listKey: string }) {
  const [data, setData] = useState<QualityListData | null>(null);
  const [page, setPage] = useState(1);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await fetchQualityList(listKey, page));
      setError("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, [listKey, page]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
            {qualityLabel(listKey)}
          </h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            {data
              ? `上架中 ${formatNumber(data.total)} 筆符合`
              : "載入中…"}
          </p>
        </div>
        <Link href="/admin" className="btn btn-ghost">
          回儀表板
        </Link>
      </div>

      {error && (
        <div
          role="alert"
          className="flex flex-wrap items-center gap-3 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-500/10 dark:text-rose-300"
        >
          <span>{error}</span>
          <button type="button" className="btn btn-ghost" onClick={() => void load()}>
            重試
          </button>
        </div>
      )}

      {loading && !data && (
        <p className="text-sm text-slate-500 dark:text-slate-400" role="status">
          載入清單…
        </p>
      )}

      {data && (
        <section className="card overflow-x-auto p-0">
          <table className="w-full min-w-[44rem] text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-left text-xs text-slate-500 dark:border-night-border dark:text-slate-400">
                <th scope="col" className="p-3 font-medium">
                  id
                </th>
                <th scope="col" className="p-3 font-medium">
                  標題
                </th>
                <th scope="col" className="p-3 font-medium">
                  行政區
                </th>
                <th scope="col" className="p-3 font-medium">
                  地址
                </th>
                <th scope="col" className="p-3 text-right font-medium">
                  租金
                </th>
                <th scope="col" className="p-3" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-night-border">
              {data.items.map((item) => {
                const link = listingLink(item);
                return (
                  <tr key={item.id}>
                    <td className="p-3 font-mono text-xs text-slate-400">{item.id}</td>
                    <td className="p-3 text-slate-700 dark:text-slate-200">
                      {item.title ?? "（無標題）"}
                    </td>
                    <td className="p-3 text-xs text-slate-500 dark:text-slate-400">
                      {item.district ?? "—"}
                    </td>
                    <td className="p-3 text-xs text-slate-500 dark:text-slate-400">
                      {item.address ?? "—"}
                    </td>
                    <td className="p-3 text-right tabular-nums text-slate-700 dark:text-slate-200">
                      {item.rent === null ? "—" : formatNumber(item.rent)}
                    </td>
                    <td className="p-3 text-right">
                      {link ? (
                        <a
                          href={link}
                          target="_blank"
                          rel="noreferrer noopener"
                          className="text-xs text-emerald-700 hover:underline dark:text-emerald-400"
                        >
                          591
                        </a>
                      ) : (
                        <span className="text-xs text-slate-300">—</span>
                      )}
                    </td>
                  </tr>
                );
              })}
              {data.items.length === 0 && (
                <tr>
                  <td colSpan={6} className="p-4 text-center text-slate-400">
                    沒有符合條件的房源
                  </td>
                </tr>
              )}
            </tbody>
          </table>

          <div className="flex items-center justify-between border-t border-slate-100 px-3 py-2 text-xs text-slate-500 dark:border-night-border dark:text-slate-400">
            <span>
              共 {formatNumber(data.total)} 筆・第 {data.page} / {data.pages} 頁
            </span>
            <span className="flex gap-2">
              <button
                type="button"
                className="btn btn-ghost py-1"
                disabled={data.page <= 1}
                onClick={() => setPage((value) => Math.max(1, value - 1))}
              >
                上一頁
              </button>
              <button
                type="button"
                className="btn btn-ghost py-1"
                disabled={data.page >= data.pages}
                onClick={() => setPage((value) => value + 1)}
              >
                下一頁
              </button>
            </span>
          </div>
        </section>
      )}
    </div>
  );
}

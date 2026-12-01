"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { CompareTable } from "@/components/CompareTable";
import { ListingDetailDialog } from "@/components/ListingDetailDialog";
import { LoginGate } from "@/components/LoginGate";
import { MemberPage } from "@/components/MemberPage";
import { api } from "@/lib/api";
import { getCompareIds, removeCompareId, setCompareIds } from "@/lib/compare";
import { houseLabel } from "@/lib/compare-model";
import {
  clearCompareCriteria,
  loadCompareCriteria,
  saveCompareCriteria,
  rankSystem,
} from "@/lib/personal-compare";
import { useLoggedIn } from "@/lib/use-logged-in";
import type {
  Card,
  Meta,
  PersonalCompareResponse,
  SavedCriteria,
} from "@/lib/types";

type UndoState = { id: number; index: number; label: string };

export default function ComparePage() {
  const [data, setData] = useState<PersonalCompareResponse | null>(null);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [criteria, setCriteria] = useState<SavedCriteria | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [undo, setUndo] = useState<UndoState | null>(null);
  const [detailId, setDetailId] = useState<number | null>(null);
  const [clearedCriteria, setClearedCriteria] = useState<SavedCriteria | null>(
    null
  );
  const requestRef = useRef(0);
  const loggedIn = useLoggedIn();

  const load = useCallback(
    async (ids: number[], nextCriteria: SavedCriteria | null) => {
      const ticket = ++requestRef.current;
      if (ids.length === 0) {
        setData(null);
        setError("");
        setLoading(false);
        return;
      }
      setError("");
      setLoading(true);
      try {
        const response = await api<PersonalCompareResponse>(
          "/api/compare/personal",
          {
            method: "POST",
            body: JSON.stringify({
              listing_ids: ids,
              criteria: nextCriteria,
            }),
          }
        );
        if (ticket !== requestRef.current) return;
        setData(response);
      } catch (e) {
        if (ticket !== requestRef.current) return;
        setError((e as Error).message);
      } finally {
        if (ticket === requestRef.current) setLoading(false);
      }
    },
    []
  );

  useEffect(() => {
    if (!loggedIn) return;
    api<Meta>("/api/meta").then(setMeta).catch(() => undefined);

    const ids = getCompareIds();
    const saved = loadCompareCriteria();
    setCriteria(saved);
    if (ids.length === 0) {
      setData(null);
      setLoading(false);
      return;
    }
    void load(ids, saved);
  }, [loggedIn, load]);

  useEffect(() => {
    if (!undo) return;
    const timer = window.setTimeout(() => setUndo(null), 6000);
    return () => window.clearTimeout(timer);
  }, [undo]);

  function handleRemove(item: Card) {
    const items = rankSystem(data?.items ?? [], data?.common_dimensions ?? []).map(({ item }) => item);
    const index = items.findIndex((candidate) => candidate.id === item.id);
    if (index === -1) return;
    const next = getCompareIds().filter((id) => id !== item.id);
    removeCompareId(item.id);
    setUndo({ id: item.id, index, label: houseLabel(item, items) });
    void load(next, criteria);
  }

  function handleUndo() {
    if (!undo) return;
    const next = [...getCompareIds()];
    next.splice(Math.min(undo.index, next.length), 0, undo.id);
    setCompareIds(next);
    setUndo(null);
    void load(next, criteria);
  }

  function closeDetail() {
    setDetailId(null);
    // 詳情裡也能加入／取消比較；清單變了就重新載入，比較表才不會和清單對不上。
    const ids = getCompareIds();
    const shown = (data?.items ?? []).map((item) => item.id);
    const changed =
      ids.length !== shown.length || ids.some((id) => !shown.includes(id));
    if (changed) void load(ids, criteria);
  }

  function handleClearCriteria() {
    const previous = criteria;
    clearCompareCriteria();
    setCriteria(null);
    setClearedCriteria(previous);
    void load(getCompareIds(), null);
  }

  function handleRestoreCriteria() {
    if (!clearedCriteria) return;
    saveCompareCriteria(clearedCriteria);
    setCriteria(clearedCriteria);
    setClearedCriteria(null);
    void load(getCompareIds(), clearedCriteria);
  }

  const items = rankSystem(data?.items ?? [], data?.common_dimensions ?? []).map(({ item }) => item);

  return (
    <MemberPage title="房屋比較" description="把喜歡的好窩放在一起，找到更適合你的選擇。">
    {!loggedIn ? <LoginGate headingLevel={2} message="登入後即可使用比較表，一次對照最多 4 間房屋。" /> : (
    <div className="compare-content space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="section-title">一起看看哪間更適合你</h2>
        <div className="text-right">
          {items.length > 0 && (
            <p className="text-sm text-slate-500 dark:text-slate-400">
              共 {items.length} 間
            </p>
          )}
          {loading && data && (
            <p className="text-xs text-slate-400 dark:text-slate-500">更新中…</p>
          )}
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700 ring-1 ring-rose-200 dark:bg-rose-500/10 dark:text-rose-300 dark:ring-rose-500/30"
        >
          <p>{error}</p>
          {criteria && (
            <button
              type="button"
              className="btn btn-ghost mt-2 px-3 py-1.5 text-xs"
              onClick={handleClearCriteria}
              disabled={loading}
            >
              清除上次搜尋條件並重試
            </button>
          )}
        </div>
      )}

      {undo && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-slate-100 px-4 py-3 text-sm text-slate-700 dark:bg-white/10 dark:text-slate-200"
        >
          <span>已將「{undo.label}」從比較移除。</span>
          <button
            type="button"
            onClick={handleUndo}
            className="btn btn-ghost px-3 py-1.5 text-xs"
          >
            復原
          </button>
        </div>
      )}

      {clearedCriteria && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-slate-100 px-4 py-3 text-sm text-slate-700 dark:bg-white/10 dark:text-slate-200"
        >
          <span>已清除上次搜尋條件。</span>
          <button
            type="button"
            onClick={handleRestoreCriteria}
            className="btn btn-ghost px-3 py-1.5 text-xs"
            disabled={loading}
          >
            復原條件
          </button>
        </div>
      )}

      {loading && !data && (
        <p className="text-sm text-slate-500 dark:text-slate-400">
          載入比較資料…
        </p>
      )}

      {!loading && items.length === 0 && !error && (
        <div className="card p-10 text-center">
          <img src="/home/cat-peek.webp" alt="" width={800} height={476} className="mx-auto mb-5 h-24 w-40 object-contain" />
          <div className="mx-auto mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-slate-100 text-slate-400 dark:bg-white/10 dark:text-slate-500">
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={1.8}
              className="h-5 w-5"
              aria-hidden="true"
            >
              <path
                d="M4 6h7v14H4zM13 6h7v9h-7z"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </div>
          <p className="font-medium text-slate-800 dark:text-slate-200">
            比較清單是空的
          </p>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            到搜尋頁把房屋加入比較，最多可以同時對照 4 間。
          </p>
          <Link href="/search" className="btn btn-primary mt-4">
            去找房
          </Link>
        </div>
      )}

      {items.length > 0 && (
        <section className="space-y-3">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="section-title">完整比較表</h2>
          </div>
          <CompareTable
            items={items}
            furniture={meta?.furniture ?? {}}
            amenities={meta?.amenities ?? {}}
            variant="page"
            onRemove={handleRemove}
            onOpenDetail={(item) => setDetailId(item.id)}
          />
        </section>
      )}
      <ListingDetailDialog id={detailId} onClose={closeDetail} />
    </div>
    )}
    </MemberPage>
  );
}

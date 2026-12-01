"use client";

import { useEffect, useRef, useState } from "react";
import {
  DEFAULT_NEARBY_RADIUS,
  searchNearbyFacilities,
  type Facility,
  type LatLng,
  type NearbyCategoryKey,
  type NearbyQuery,
} from "@/lib/nearby";

export type NearbyFetcher = (query: NearbyQuery) => Promise<Facility[]>;

export type NearbyFacilitiesState = {
  category: NearbyCategoryKey | null;
  radius: number;
  facilities: Facility[];
  loading: boolean;
  error: string;
  selectedId: string | null;
  focus: { id: string; nonce: number } | null;
  canManualRefresh: boolean;
  selectCategory: (category: NearbyCategoryKey) => void;
  setRadius: (radius: number) => void;
  selectFacility: (id: string | null) => void;
  manualRefresh: () => void;
  retry: () => void;
};

const MANUAL_COOLDOWN_MS = 60_000;
// 同一間房源的手動更新冷卻要跨面板開關，所以放在模組層（key 是 listingId）。
const manualRefreshAt = new Map<number, number>();

type LoadOptions = {
  /** 略過元件快取，讓 YouBike 的 60 秒模組快取決定要不要連網。 */
  revalidate?: boolean;
  /** 手動更新：連模組快取都繞過。 */
  force?: boolean;
  /** 背景更新：不顯示 loading、不清空現有清單。 */
  silent?: boolean;
};

/**
 * 設施查詢狀態機。
 *
 * - 只有 selectCategory / setRadius 會觸發查詢；地圖拖曳或重新渲染都不會。
 * - 成功的結果放在元件記憶體（不寫入 storage），換房源就清空。
 * - YouBike 每 5 分鐘背景更新一次；使用者可按「重新整理」，同一房源每分鐘最多一次。
 */
export function useNearbyFacilities({
  listingId,
  center,
  enabled = true,
  fetcher = searchNearbyFacilities,
  autoRefreshMs = 0,
}: {
  listingId: number;
  center: LatLng | null;
  enabled?: boolean;
  fetcher?: NearbyFetcher;
  autoRefreshMs?: number;
}): NearbyFacilitiesState {
  const [category, setCategory] = useState<NearbyCategoryKey | null>(null);
  const [radius, setRadiusState] = useState<number>(DEFAULT_NEARBY_RADIUS);
  const [facilities, setFacilities] = useState<Facility[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [focus, setFocus] = useState<{ id: string; nonce: number } | null>(
    null
  );
  const [manualCooldownUntil, setManualCooldownUntil] = useState(0);
  const cache = useRef(new Map<string, Facility[]>());
  const ticket = useRef(0);
  const focusNonce = useRef(0);

  // 換房源一律重來，避免沿用上一間的結果或進行中的請求。
  useEffect(() => {
    cache.current.clear();
    ticket.current += 1;
    setCategory(null);
    setFacilities([]);
    setLoading(false);
    setError("");
    setSelectedId(null);
    setFocus(null);
    const until = (manualRefreshAt.get(listingId) ?? 0) + MANUAL_COOLDOWN_MS;
    setManualCooldownUntil(until > Date.now() ? until : 0);
  }, [listingId]);

  // 冷卻時間到就重新啟用按鈕，讓 UI 不用自己倒數。
  useEffect(() => {
    if (!manualCooldownUntil) return;
    const remaining = manualCooldownUntil - Date.now();
    if (remaining <= 0) {
      setManualCooldownUntil(0);
      return;
    }
    const timer = setTimeout(() => setManualCooldownUntil(0), remaining);
    return () => clearTimeout(timer);
  }, [manualCooldownUntil]);

  function keyOf(target: NearbyCategoryKey, targetRadius: number) {
    return `${listingId}:${target}:${targetRadius}`;
  }

  async function load(
    target: NearbyCategoryKey,
    targetRadius: number,
    options: LoadOptions = {}
  ) {
    if (!center || !enabled) return;
    const key = keyOf(target, targetRadius);
    const cached = cache.current.get(key);
    if (cached && !options.revalidate && !options.force) {
      ticket.current += 1;
      setFacilities(cached);
      setLoading(false);
      setError("");
      return;
    }

    const current = ++ticket.current;
    if (!options.silent) {
      setLoading(true);
      setError("");
      setFacilities([]);
    }
    try {
      const result = await fetcher({
        center,
        radius: targetRadius,
        category: target,
        force: options.force,
      });
      // 期間切了分類／半徑或換房源，舊回應直接丟掉。
      if (current !== ticket.current) return;
      cache.current.set(key, result);
      setFacilities(result);
    } catch {
      if (current !== ticket.current) return;
      // 背景更新失敗時保留舊資料，不要蓋掉畫面上的數字。
      if (!options.silent) setError("附近設施查詢失敗，請稍後再試。");
    } finally {
      if (current === ticket.current && !options.silent) setLoading(false);
    }
  }

  function selectCategory(next: NearbyCategoryKey) {
    setCategory(next);
    setSelectedId(null);
    setFocus(null);
    // YouBike 每次都重新確認模組快取是否過期；其他分類沿用本次瀏覽的結果。
    void load(next, radius, { revalidate: next === "youbike" });
  }

  function setRadius(next: number) {
    setRadiusState(next);
    // 還沒選分類就只調整圓圈，不打 API。
    if (category) void load(category, next);
  }

  function selectFacility(id: string | null) {
    setSelectedId(id);
    if (!id) return;
    focusNonce.current += 1;
    setFocus({ id, nonce: focusNonce.current });
  }

  function manualRefresh() {
    if (!category || !center || !enabled) return;
    const now = Date.now();
    if (manualCooldownUntil > now) return;
    manualRefreshAt.set(listingId, now);
    setManualCooldownUntil(now + MANUAL_COOLDOWN_MS);
    void load(category, radius, { force: true, silent: true });
  }

  function retry() {
    if (!category) return;
    cache.current.delete(keyOf(category, radius));
    void load(category, radius, { force: true });
  }

  // YouBike 每 5 分鐘背景更新；分頁在背景時跳過，避免無意義的外部請求。
  useEffect(() => {
    if (!autoRefreshMs || category !== "youbike") return;
    const timer = setInterval(() => {
      if (document.visibilityState !== "visible") return;
      void load(category, radius, { revalidate: true, silent: true });
    }, autoRefreshMs);
    return () => clearInterval(timer);
    // load 依賴 center；它的值在同一個房源內不變，因此不列入 dependencies。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoRefreshMs, category, radius, listingId, center?.lat, center?.lng]);

  return {
    category,
    radius,
    facilities,
    loading,
    error,
    selectedId,
    focus,
    canManualRefresh: manualCooldownUntil === 0,
    selectCategory,
    setRadius,
    selectFacility,
    manualRefresh,
    retry,
  };
}

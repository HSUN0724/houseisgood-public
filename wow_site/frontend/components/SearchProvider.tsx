"use client";

import {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
  type Dispatch,
  type ReactNode,
  type SetStateAction,
} from "react";
import { api } from "@/lib/api";
import { saveCompareCriteria } from "@/lib/personal-compare";
import {
  loadAppliedCriteria,
  saveAppliedCriteria,
} from "@/lib/search-criteria";
import { initialForm, toCriteria, type Form } from "@/lib/search-form";
import type {
  Criteria,
  Meta,
  SearchPreferences,
  SearchResponse,
} from "@/lib/types";

type SkeletonStage = "show" | "fade" | "hidden";
const SKELETON_FADE_MS = 300;

type SearchContextValue = {
  meta: Meta | null;
  form: Form;
  setForm: Dispatch<SetStateAction<Form>>;
  criteria: Criteria | null;
  result: SearchResponse | null;
  resultVersion: number;
  skeletonStage: SkeletonStage;
  loading: boolean;
  reranking: boolean;
  error: string;
  openFilters: Record<string, boolean>;
  toggleFilter: (key: string) => void;
  run: (
    next: Criteria,
    page?: number,
    remember?: boolean,
    preferences?: SearchPreferences,
    silent?: boolean
  ) => Promise<boolean>;
  rerank: (preferences: SearchPreferences) => void;
  loadMeta: () => void;
  ensureLoaded: () => void;
};

const SearchContext = createContext<SearchContextValue | null>(null);

export function SearchProvider({ children }: { children: ReactNode }) {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [form, setForm] = useState<Form>(initialForm);
  const [criteria, setCriteria] = useState<Criteria | null>(null);
  const [result, setResult] = useState<SearchResponse | null>(null);
  const [resultVersion, setResultVersion] = useState(0);
  const [skeletonStage, setSkeletonStage] = useState<SkeletonStage>("show");
  const [openFilters, setOpenFilters] = useState<Record<string, boolean>>({});
  const skeletonTimer = useRef<number | null>(null);
  const rerankTimer = useRef<number | null>(null);
  const requestRef = useRef(0);
  const [loading, setLoading] = useState(true);
  const [reranking, setReranking] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    return () => {
      if (skeletonTimer.current) window.clearTimeout(skeletonTimer.current);
      if (rerankTimer.current) window.clearTimeout(rerankTimer.current);
    };
  }, []);

  function toggleFilter(key: string) {
    setOpenFilters((current) => ({ ...current, [key]: !current[key] }));
  }

  async function run(
    next: Criteria,
    page = 1,
    remember = true,
    preferences?: SearchPreferences,
    silent = false
  ) {
    if (skeletonTimer.current) window.clearTimeout(skeletonTimer.current);
    if (rerankTimer.current) {
      window.clearTimeout(rerankTimer.current);
      rerankTimer.current = null;
    }
    const ticket = ++requestRef.current;
    // 地圖平移造成的重搜走 silent：保留舊結果與畫面，不重播 skeleton，
    // 也不遞增 resultVersion（否則已開啟的詳情會被迫關閉）。
    if (!silent) {
      setLoading(true);
      setReranking(false);
      setSkeletonStage("show");
    }
    setError("");
    try {
      const data = await api<SearchResponse>(
        preferences ? "/api/search/rank" : "/api/search",
        {
          method: "POST",
          body: JSON.stringify(
            preferences
              ? { criteria: { ...next, page }, preferences }
              : { ...next, page }
          ),
        }
      );
      if (ticket !== requestRef.current) return false;
      setCriteria({ ...next, page });
      saveAppliedCriteria({ ...next, page });
      setResult(data);
      if (remember) saveCompareCriteria(next);
      if (!silent) {
        setResultVersion((value) => value + 1);
        setSkeletonStage("fade");
        skeletonTimer.current = window.setTimeout(
          () => setSkeletonStage("hidden"),
          SKELETON_FADE_MS
        );
      }
      return true;
    } catch (e) {
      if (ticket !== requestRef.current) return false;
      setError((e as Error).message);
      setSkeletonStage("hidden");
      return false;
    } finally {
      if (ticket === requestRef.current) setLoading(false);
    }
  }

  async function applyRerank(
    next: Criteria,
    page: number,
    preferences: SearchPreferences
  ) {
    const ticket = ++requestRef.current;
    setReranking(true);
    setError("");
    try {
      const data = await api<SearchResponse>("/api/search/rank", {
        method: "POST",
        body: JSON.stringify({ criteria: { ...next, page }, preferences }),
      });
      if (ticket !== requestRef.current) return;
      setResult(data);
    } catch (e) {
      if (ticket === requestRef.current) setError((e as Error).message);
    } finally {
      if (ticket === requestRef.current) setReranking(false);
    }
  }

  // 偏好變更只重算目前頁碼，debounce 後送出；不重設篩選條件。
  function rerank(preferences: SearchPreferences) {
    if (!criteria || loading) return;
    if (rerankTimer.current) window.clearTimeout(rerankTimer.current);
    const nextCriteria = criteria;
    const page = result?.page ?? 1;
    rerankTimer.current = window.setTimeout(() => {
      rerankTimer.current = null;
      void applyRerank(nextCriteria, page, preferences);
    }, 300);
  }

  function loadMeta() {
    if (!meta) api<Meta>("/api/meta").then(setMeta).catch((e) => setError(e.message));
  }

  // 只在還沒有資料時載入；從詳細頁返回時直接沿用既有結果，不再打 API。
  function ensureLoaded() {
    loadMeta();
    if (!result) void run(toCriteria(initialForm, 1), 1, false);
  }

  return (
    <SearchContext.Provider
      value={{
        meta,
        form,
        setForm,
        criteria,
        result,
        resultVersion,
        skeletonStage,
        loading,
        reranking,
        error,
        openFilters,
        toggleFilter,
        run,
        rerank,
        loadMeta,
        ensureLoaded,
      }}
    >
      {children}
    </SearchContext.Provider>
  );
}

export function useSearch() {
  const context = useContext(SearchContext);
  if (!context) throw new Error("useSearch 必須在 SearchProvider 內使用");
  return context;
}

export function useSearchCriteria() {
  const current = useContext(SearchContext)?.criteria ?? null;
  const [restored, setRestored] = useState<Criteria | null>(null);

  useEffect(() => {
    if (!current) setRestored(loadAppliedCriteria());
  }, [current]);

  return current ?? restored;
}

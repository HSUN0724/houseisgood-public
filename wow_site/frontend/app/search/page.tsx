"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { FilterSection } from "@/components/FilterSection";
import {
  NecessaryButton,
  RoomSelect,
  TriStateButton,
} from "@/components/FilterButtons";
import { DistrictMultiSelect } from "@/components/DistrictMultiSelect";
import { ListingCard } from "@/components/ListingCard";
import { ListingDetailDialog } from "@/components/ListingDetailDialog";
import { ListingMap } from "@/components/ListingMap";
import { MatchDialog } from "@/components/MatchDialog";
import { HeroSubtitle } from "@/components/MemberPage";
import { PromoCarousel } from "@/components/PromoCarousel";
import { RentRange } from "@/components/RentRange";
import { SearchFilterBar } from "@/components/SearchFilterBar";
import { SearchRanking } from "@/components/SearchRanking";
import { SearchSummary } from "@/components/SearchSummary";
import { useSearch } from "@/components/SearchProvider";
import { api, NETWORK_ERROR } from "@/lib/api";
import { withTypedMax } from "@/lib/rent-range";
import { detectRankOverlaps } from "@/lib/rank-overlaps";
import {
  BASIC_PREFERENCE_AMENITY_KEYS,
  BASIC_PREFERENCE_FURNITURE_KEYS,
  NECESSARY_AMENITY_KEYS,
} from "@/lib/filter-items";
import {
  PAGE_SIZE,
  fromCriteria,
  initialForm,
  nextRole,
  roomFiltersApply,
  toCriteria,
  type Form,
} from "@/lib/search-form";
import {
  parseSearchFilters,
  buildCriteriaHref,
  rememberSearchHref,
} from "@/lib/search-url";
import {
  EMPTY_SEARCH_PREFERENCES,
  hasSearchConditions,
  loadSearchPreferences,
  prefillPriorityThresholds,
  saveSearchPreferences,
} from "@/lib/search-rank";
import type {
  Card,
  Criteria,
  MapBounds,
  MapMarker,
  MapSearchResponse,
  Relaxation,
  SearchPreferences,
} from "@/lib/types";

function useIsDesktop() {
  const [isDesktop, setIsDesktop] = useState(true);
  useEffect(() => {
    const query = window.matchMedia("(min-width: 640px)");
    const update = () => setIsDesktop(query.matches);
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  return isDesktop;
}

function ResultsSkeleton() {
  return (
    <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3" aria-hidden="true">
      {Array.from({ length: 6 }).map((_, index) => (
        <div
          key={index}
          className="flex flex-col overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm dark:border-night-border dark:bg-night-card dark:shadow-none"
        >
          <div className="aspect-[4/3] animate-pulse bg-slate-200/70 dark:bg-white/10" />
          <div className="flex flex-1 flex-col gap-2.5 p-4">
            <div className="h-6 w-24 animate-pulse rounded bg-slate-200 dark:bg-white/10" />
            <div className="space-y-1.5">
              <div className="h-4 w-11/12 animate-pulse rounded bg-slate-200/80 dark:bg-white/10" />
              <div className="h-4 w-2/3 animate-pulse rounded bg-slate-200/80 dark:bg-white/10" />
            </div>
            <div className="h-3.5 w-3/4 animate-pulse rounded bg-slate-100 dark:bg-white/5" />
            <div className="flex gap-1">
              {Array.from({ length: 3 }).map((_, chip) => (
                <div
                  key={chip}
                  className="h-4 w-12 animate-pulse rounded-md bg-slate-100 dark:bg-white/5"
                />
              ))}
            </div>
            <div className="mt-auto flex items-center gap-2 border-t border-slate-100 pt-3 dark:border-white/10">
              <div className="h-7 w-16 animate-pulse rounded-lg bg-slate-100 dark:bg-white/5" />
              <div className="h-7 w-16 animate-pulse rounded-lg bg-slate-100 dark:bg-white/5" />
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

function ViewToggle({
  view,
  onChange,
}: {
  view: "list" | "map";
  onChange: (view: "list" | "map") => void;
}) {
  return (
    <div
      role="group"
      aria-label="顯示模式"
      className="inline-flex overflow-hidden rounded-lg border border-slate-200 text-xs dark:border-night-border"
    >
      {(
        [
          ["list", "列表"],
          ["map", "地圖"],
        ] as const
      ).map(([value, label]) => (
        <button
          key={value}
          type="button"
          aria-pressed={view === value}
          className={`px-3 py-1.5 font-medium transition ${
            view === value
              ? "bg-forest text-cream"
              : "bg-white text-slate-600 hover:bg-slate-50 dark:bg-night-card dark:text-slate-300 dark:hover:bg-white/5"
          }`}
          onClick={() => onChange(value)}
        >
          {label}
        </button>
      ))}
    </div>
  );
}

export default function SearchPage() {
  const {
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
  } = useSearch();
  const router = useRouter();

  const [preferences, setPreferences] = useState<SearchPreferences>(
    EMPTY_SEARCH_PREFERENCES
  );
  const [appliedPreferences, setAppliedPreferences] =
    useState<SearchPreferences>(EMPTY_SEARCH_PREFERENCES);
  const isDesktop = useIsDesktop();
  const [openMatchId, setOpenMatchId] = useState<number | null>(null);
  const [dialogCard, setDialogCard] = useState<Card | null>(null);
  const [detailId, setDetailId] = useState<number | null>(null);
  // 地圖：viewMode 決定版面，mapBounds 是目前套用到搜尋的範圍。
  const [viewMode, setViewMode] = useState<"list" | "map">("list");
  const mapAsideRef = useRef<HTMLElement>(null);
  const [mapMarkers, setMapMarkers] = useState<MapMarker[]>([]);
  const [mapTruncated, setMapTruncated] = useState(false);
  const [mapLoading, setMapLoading] = useState(false);
  const [mapBounds, setMapBounds] = useState<MapBounds | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [hoveredId, setHoveredId] = useState<number | null>(null);
  const [focus, setFocus] = useState<{ id: number; nonce: number } | null>(null);
  const markerTicket = useRef(0);
  const markerKey = useRef<string | null>(null);

  useEffect(() => {
    setOpenMatchId(null);
    setDialogCard(null);
    setDetailId(null);
  }, [resultVersion]);

  useEffect(() => {
    if (isDesktop) setDialogCard(null);
  }, [isDesktop]);

  useEffect(() => {
    loadMeta();
    rememberSearchHref(window.location.pathname + window.location.search);
    const parsed = parseSearchFilters(window.location.search);
    const nextForm = parsed ? { ...initialForm, ...parsed.form } : initialForm;
    const base = toCriteria(nextForm, parsed?.page ?? 1);
    // 網址帶 bbox／view 代表使用者上次就停在那個地圖範圍，直接沿用。
    const nextCriteria: Criteria = parsed?.bounds
      ? { ...base, bounds: parsed.bounds }
      : base;
    if (parsed?.bounds) setMapBounds(parsed.bounds);
    // 先還原欄位；即使 Provider 已保留同一批結果，畫面也須與查詢一致。
    setForm(nextForm);
    if (parsed?.view === "map") setViewMode("map");

    const prepared = prefillPriorityThresholds(
      loadSearchPreferences(),
      nextCriteria
    );
    const ranked = hasSearchConditions(nextCriteria);
    setPreferences(prepared);
    saveSearchPreferences(prepared);
    setAppliedPreferences(ranked ? prepared : EMPTY_SEARCH_PREFERENCES);
    if (
      result &&
      criteria &&
      JSON.stringify(criteria) === JSON.stringify(nextCriteria)
    ) {
      return;
    }

    void run(
      nextCriteria,
      nextCriteria.page,
      parsed !== null,
      ranked ? prepared : undefined
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    setPreferences(loadSearchPreferences());
  }, []);

  // 也記住地圖平移等 silent 查詢，讓收藏頁返回時使用實際顯示的條件。
  useEffect(() => {
    if (criteria) rememberSearchHref(buildCriteriaHref(criteria, viewMode === "map" ? "map" : undefined));
  }, [criteria, viewMode]);

  function syncUrl(
    next: Criteria,
    page: number,
    view: "list" | "map" = viewMode
  ) {
    const href = buildCriteriaHref(
      { ...next, page },
      view === "map" ? "map" : undefined
    );
    rememberSearchHref(href);
    router.replace(href, { scroll: false });
  }

  function searchWith(
    next: Criteria,
    page = 1,
    bounds: MapBounds | null = mapBounds
  ) {
    // 地圖已經套用的範圍要繼續跟著篩選條件，不能一改條件就跳回全區。
    const merged: Criteria = { ...next };
    if (bounds) merged.bounds = bounds;
    else delete merged.bounds;
    const prepared = prefillPriorityThresholds(preferences, merged);
    const ranked = hasSearchConditions(merged);
    setPreferences(prepared);
    saveSearchPreferences(prepared);
    void run(merged, page, true, ranked ? prepared : undefined).then((ok) => {
      if (ok) {
        setAppliedPreferences(
          ranked ? prepared : EMPTY_SEARCH_PREFERENCES
        );
        syncUrl(merged, page);
      }
    });
  }

  async function loadMarkers(criterion: Criteria) {
    const ticket = ++markerTicket.current;
    setMapLoading(true);
    try {
      const data = await api<MapSearchResponse>("/api/search/map", {
        method: "POST",
        body: JSON.stringify({ ...criterion, page: 1, page_size: 20 }),
      });
      if (ticket !== markerTicket.current) return;
      setMapMarkers(data.markers);
      setMapTruncated(data.truncated);
    } catch {
      // 地圖失敗不覆蓋列表的錯誤訊息，保留上一次的標記。
    } finally {
      if (ticket === markerTicket.current) setMapLoading(false);
    }
  }

  // 地圖停止移動後：silent 更新列表，不重播 skeleton、不關掉已開的詳情。
  function handleViewportChange(bounds: MapBounds) {
    setMapBounds(bounds);
    // 用「已送出」的條件，避免只是拖曳地圖就把尚未套用的表單變更一起送出。
    const base = criteria ?? toCriteria(form, 1);
    const next: Criteria = { ...base, page: 1, bounds };
    const prepared = prefillPriorityThresholds(preferences, next);
    void run(
      next,
      1,
      false,
      hasSearchConditions(next) ? prepared : undefined,
      true
    );
  }

  function setView(next: "list" | "map") {
    setViewMode(next);
    syncUrl(criteria ?? toCriteria(form, 1), result?.page ?? 1, next);
    // 兩種模式高度算法不同，切換時回到頂端避免停在半空。
    window.scrollTo(0, 0);
  }

  function showOnMap(id: number) {
    setSelectedId(id);
    setFocus({ id, nonce: Date.now() });
    if (viewMode !== "map") setView("map");
    // 手機與平板地圖在列表上方，捲回去才看得到標記；寬螢幕地圖就在旁邊，不必捲。
    else if (window.innerWidth < 1280) {
      mapAsideRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  function clearBounds() {
    setMapBounds(null);
    setSelectedId(null);
    searchWith(criteria ?? toCriteria(form, 1), 1, null);
  }

  // 地圖模式的橫列：改了就套用。換行政區時清掉地圖範圍，
  // 否則「只看中正區」會被目前的大安區 bbox 再濾一次。
  function applyFilters(next: Form, clearBounds = false) {
    setForm(next);
    if (clearBounds) setMapBounds(null);
    searchWith(toCriteria(next, 1), 1, clearBounds ? null : mapBounds);
  }

  // 標記跟著「已送出」的條件更新，平移時由 handleViewportChange 觸發。
  useEffect(() => {
    if (viewMode !== "map" || !criteria) return;
    // 標記跟 page 無關；用固定的 page=1 當 key，地圖模式下換頁就不會
    // 多打一次 /api/search/map。
    const key = JSON.stringify({ ...criteria, page: 1 });
    if (markerKey.current === key) return;
    markerKey.current = key;
    void loadMarkers(criteria);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [viewMode, criteria]);

  function handlePreferencesChange(next: SearchPreferences) {
    const prepared = prefillPriorityThresholds(next, toCriteria(form, 1));
    setPreferences(prepared);
    setAppliedPreferences(prepared);
    saveSearchPreferences(prepared);
    // 生活優先變更後自動重排（provider 內建 300ms debounce）。
    rerank(prepared);
  }

  function toggleType(kind: number) {
    const types = form.types.includes(kind)
      ? form.types.filter((item) => item !== kind)
      : [...form.types, kind];
    applyFilters({ ...form, types });
  }

  function toggleRenovation(tier: string) {
    const renovationTiers = form.renovationTiers.includes(tier)
      ? form.renovationTiers.filter((item) => item !== tier)
      : [...form.renovationTiers, tier];
    applyFilters({ ...form, renovationTiers });
  }

  function toggleNecessaryAmenity(key: string) {
    const role = form.amenityRoles[key] ?? "";
    applyFilters({
      ...form,
      amenityRoles: {
        ...form.amenityRoles,
        [key]: role === "required" ? "" : "required",
      },
    });
  }

  function cycleRole(key: string, group: "amenities" | "furniture") {
    const roles = group === "amenities" ? form.amenityRoles : form.roles;
    const role = nextRole(roles[key] ?? "");
    applyFilters({
      ...form,
      [group === "amenities" ? "amenityRoles" : "roles"]: {
        ...roles,
        [key]: role,
      },
    });
  }

  function clearRequired(key: string) {
    applyFilters({
      ...form,
      amenityRoles: {
        ...form.amenityRoles,
        [key]: "",
      },
    });
  }

  function toggleMatch(card: Card) {
    if (isDesktop) {
      setOpenMatchId((current) => (current === card.id ? null : card.id));
      return;
    }
    setDialogCard(card);
  }

  function applyRelaxation(step: Relaxation) {
    const relaxed = fromCriteria(step.criteria);
    setForm(relaxed);
    searchWith({ ...step.criteria, page: 1, page_size: PAGE_SIZE }, 1);
  }

  function reset() {
    const next = toCriteria(initialForm, 1);
    setForm(initialForm);
    setPreferences(EMPTY_SEARCH_PREFERENCES);
    setAppliedPreferences(EMPTY_SEARCH_PREFERENCES);
    saveSearchPreferences(EMPTY_SEARCH_PREFERENCES);
    setOpenMatchId(null);
    setDialogCard(null);
    setDetailId(null);
    setMapBounds(null);
    setSelectedId(null);
    void run(next, 1).then((ok) => {
      if (ok) syncUrl(next, 1);
    });
  }

  const showRooms = roomFiltersApply(form.types);
  const totalPages = result ? Math.ceil(result.total / result.page_size) : 0;
  const draftCriteria = toCriteria(form, 1);
  const rankMeta = result?.rank_meta ?? null;
  const overlaps = meta
    ? detectRankOverlaps(draftCriteria, preferences, {
        amenities: meta.amenities,
        furniture: meta.furniture,
        basicItemKeys: meta.basic_item_keys ?? [],
        medians: rankMeta?.medians ?? null,
      })
    : [];
  const appliedOverlaps =
    criteria && meta
      ? detectRankOverlaps(criteria, appliedPreferences, {
          amenities: meta.amenities,
          furniture: meta.furniture,
          basicItemKeys: meta.basic_item_keys ?? [],
          medians: rankMeta?.medians ?? null,
        })
      : [];

  const necessaryItems = NECESSARY_AMENITY_KEYS.map((key) => ({
    key,
    label: meta?.amenities[key] ?? key,
  }));
  const preferenceAmenities = BASIC_PREFERENCE_AMENITY_KEYS.map((key) => ({
    key,
    label: meta?.amenities[key] ?? key,
  }));
  const preferenceFurniture = BASIC_PREFERENCE_FURNITURE_KEYS.map((key) => ({
    key,
    label: meta?.furniture[key] ?? key,
  }));
  const necessaryCount = necessaryItems.filter(
    (item) => form.amenityRoles[item.key] === "required"
  ).length;
  const preferenceRoles = [
    ...preferenceAmenities.map(
      (item) => form.amenityRoles[item.key] ?? ""
    ),
    ...preferenceFurniture.map((item) => form.roles[item.key] ?? ""),
  ];
  const preferenceCounts = {
    required: preferenceRoles.filter((role) => role === "required").length,
    preferred: preferenceRoles.filter((role) => role === "preferred").length,
  };
  const appliedDraftCriteria = criteria
    ? toCriteria(fromCriteria(criteria), 1)
    : null;
  const hasUnappliedChanges =
    (appliedDraftCriteria !== null &&
      JSON.stringify(draftCriteria) !== JSON.stringify(appliedDraftCriteria)) ||
    JSON.stringify(preferences) !== JSON.stringify(appliedPreferences);

  return (
    <div
      className={
        viewMode === "map"
          ? "search-page search-page-map flex min-h-0 flex-1 flex-col"
          : "search-page space-y-7"
      }
    >
      {viewMode === "list" && (
        <header className="home-hero search-hero relative isolate overflow-hidden">
          <div className="relative z-10 mx-auto max-w-xl text-center">
            <p className="mb-3 text-xs font-semibold tracking-[0.2em] text-forest/75 dark:text-cream/75">每一種生活，都值得一個好窩。</p>
            <h1 className="font-display text-4xl font-black tracking-tight text-forest sm:text-5xl dark:text-cream">開始找房</h1>
            <p className="mt-4 text-sm leading-6 text-forest/80 dark:text-cream/80">
              <HeroSubtitle text="先選你想住的地方，其他條件可以再慢慢調整。" />
            </p>
          </div>
        </header>
      )}

      {viewMode === "map" && (
        <div className="shrink-0 px-3 sm:px-5">
          <div className="mx-auto max-w-[112rem]">
            <SearchFilterBar
              form={form}
              meta={meta}
              loading={loading}
              openFilters={openFilters}
              onToggleFilter={toggleFilter}
              rankMeta={rankMeta}
              preferences={preferences}
              draftCriteria={draftCriteria}
              overlaps={overlaps}
              reranking={reranking}
              onApply={applyFilters}
              onFormChange={setForm}
              onReset={reset}
              resultTotal={result?.total ?? null}
              onPreferencesChange={handlePreferencesChange}
              onClearRequired={clearRequired}
              viewToggle={<ViewToggle view={viewMode} onChange={setView} />}
            />
          </div>
        </div>
      )}

      <div
        className={
          viewMode === "map"
            ? "flex min-h-0 flex-1 flex-col px-3 pb-3 pt-3 sm:px-5 xl:pb-5"
            : undefined
        }
      >
      <div
        className={
          viewMode === "map"
            ? "mx-auto flex min-h-0 w-full max-w-[112rem] flex-1 flex-col gap-3 xl:grid xl:grid-cols-2 xl:gap-5"
            : "search-body mx-auto grid max-w-[96rem] items-start gap-7 px-4 sm:px-6 lg:px-8 xl:grid-cols-[320px_minmax(0,1fr)]"
        }
      >
      {viewMode === "list" && (
      <section id="search-form" aria-label="搜尋條件" className="search-filters card min-w-0 p-5 sm:p-6">
        <div className="mb-6 flex items-center justify-between gap-3">
          <h2 className="font-display text-xl font-black text-forest dark:text-cream">篩選條件</h2>
          <button type="button" onClick={reset} disabled={loading} className="text-xs text-forest underline underline-offset-4 disabled:opacity-50 dark:text-cream">清除全部</button>
        </div>
        <form
          className="space-y-6"
          onSubmit={(event) => {
            event.preventDefault();
            searchWith(toCriteria(form, 1), 1);
          }}
        >
          <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-1">
            <RentRange
              min={form.rent_min}
              max={form.rent_max}
              onApply={(min, max) => {
                if (min === form.rent_min && max === form.rent_max) return;
                applyFilters({ ...form, rent_min: min, rent_max: max });
              }}
              onChangeMax={(nextMax) => {
                const next = withTypedMax(form.rent_min, nextMax);
                setForm((current) => ({
                  ...current,
                  rent_min: next.min,
                  rent_max: next.max,
                }));
              }}
            />

            <fieldset>
              <legend className="label">房屋類型</legend>
              <div className="flex flex-wrap gap-2">
                {meta ? (
                  Object.entries(meta.rental_types).map(([kind, label]) => (
                    <label
                      key={kind}
                      className={`chip ${form.types.includes(Number(kind)) ? "chip-on" : ""}`}
                    >
                      <input
                        type="checkbox"
                        className="sr-only"
                        checked={form.types.includes(Number(kind))}
                        onChange={() => toggleType(Number(kind))}
                      />
                      {label}
                    </label>
                  ))
                ) : (
                  <span className="h-8 w-20 animate-pulse rounded-full bg-slate-100 dark:bg-white/10" />
                )}
              </div>
            </fieldset>
          </div>

          {showRooms && (
            <fieldset>
              <legend className="label">格局（僅整層住家）</legend>
              <div className="grid max-w-md grid-cols-3 gap-2">
                <RoomSelect
                  label="臥室"
                  unit="房"
                  value={form.bedrooms}
                  onChange={(value) =>
                    applyFilters({ ...form, bedrooms: value })
                  }
                />
                <RoomSelect
                  label="客廳"
                  unit="廳"
                  value={form.living_rooms}
                  onChange={(value) =>
                    applyFilters({ ...form, living_rooms: value })
                  }
                />
                <RoomSelect
                  label="衛浴"
                  unit="衛"
                  value={form.bathrooms}
                  onChange={(value) =>
                    applyFilters({ ...form, bathrooms: value })
                  }
                />
              </div>
            </fieldset>
          )}
          {!showRooms && (
            <p className="text-xs text-slate-500 dark:text-slate-400">
              格局只適用整層住家；勾選整層住家後即可設定房／廳／衛。
            </p>
          )}

          <fieldset>
            <legend className="label">
              行政區 <span className="font-normal normal-case tracking-normal text-slate-400 dark:text-slate-500">（可多選）</span>
            </legend>
            <DistrictMultiSelect
              value={form.districts}
              onChange={(districts) => {
                // 換行政區就清掉目前地圖範圍，避免被舊 bbox 再濾一次。
                applyFilters({ ...form, city: undefined, districts }, true);
              }}
            />
          </fieldset>

          {meta?.renovation_tiers && (
            <fieldset>
              <legend className="label">
                裝潢等級 <span className="font-normal normal-case tracking-normal text-slate-400 dark:text-slate-500">（可多選）</span>
              </legend>
              <div className="flex flex-wrap gap-2">
                {Object.entries(meta.renovation_tiers).map(([tier, label]) => (
                  <label
                    key={tier}
                    className={`chip ${form.renovationTiers.includes(tier) ? "chip-on" : ""}`}
                  >
                    <input
                      type="checkbox"
                      className="sr-only"
                      checked={form.renovationTiers.includes(tier)}
                      onChange={() => toggleRenovation(tier)}
                    />
                    {label}
                  </label>
                ))}
              </div>
              <p className="mt-2 text-xs leading-5 text-slate-500 dark:text-slate-400">
                依刊登照片推估，僅供參考；結果依符合程度排序。
              </p>
            </fieldset>
          )}

          <div className="grid gap-3">
            <FilterSection
              title="1.哪些設施是一定要有的?"
              hint="不符合的房屋將不會出現在搜尋結果中。"
              required={necessaryCount}
              preferred={0}
              open={openFilters.necessary ?? false}
              onToggle={() => toggleFilter("necessary")}
            >
              {meta ? (
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-2">
                  {necessaryItems.map((item) => (
                    <NecessaryButton
                      key={item.key}
                      label={item.label}
                      active={form.amenityRoles[item.key] === "required"}
                      onClick={() => toggleNecessaryAmenity(item.key)}
                    />
                  ))}
                </div>
              ) : (
                <p className="text-sm text-slate-400 dark:text-slate-500">載入中…</p>
              )}
            </FilterSection>

            <FilterSection
              title="2.你希望房子有哪些設備?"
              hint="選擇你喜歡的設施，按一下是加分，擁有這些設備的房屋會優先推薦；按兩下是必要，房屋必須要有這些設備才會出現在結果裡"
              required={preferenceCounts.required}
              preferred={preferenceCounts.preferred}
              open={openFilters.preferences ?? false}
              onToggle={() => toggleFilter("preferences")}
            >
              {meta ? (
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-2">
                  {preferenceAmenities.map((item) => (
                    <TriStateButton
                      key={item.key}
                      label={item.label}
                      role={form.amenityRoles[item.key] ?? ""}
                      onClick={() => cycleRole(item.key, "amenities")}
                    />
                  ))}
                  {preferenceFurniture.map((item) => (
                    <TriStateButton
                      key={item.key}
                      label={item.label}
                      role={form.roles[item.key] ?? ""}
                      onClick={() => cycleRole(item.key, "furniture")}
                    />
                  ))}
                </div>
              ) : (
                <p className="text-sm text-slate-400 dark:text-slate-500">載入中…</p>
              )}
            </FilterSection>
          </div>

          <SearchRanking
            rankMeta={rankMeta}
            total={result?.total ?? 0}
            preferences={preferences}
            criteria={draftCriteria}
            overlaps={overlaps}
            reranking={reranking}
            onPreferencesChange={handlePreferencesChange}
            onClearRequired={clearRequired}
          />

          <div className="flex flex-wrap items-center gap-3 border-t border-slate-100 pt-5 dark:border-white/10">
            <button type="submit" className="btn btn-primary px-5" disabled={loading}>
              {loading && (
                <span
                  className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white/40 border-t-white"
                  aria-hidden="true"
                />
              )}
              {loading ? "搜尋中…" : "搜尋房屋"}
            </button>
            <button type="button" className="btn btn-ghost" onClick={reset} disabled={loading}>
              重設條件
            </button>
            {hasUnappliedChanges && (
              <p className="text-xs text-amber-700 dark:text-amber-400">
                有尚未套用的變更，按「搜尋房屋」套用。
              </p>
            )}
            {result && (
              <p className="text-xs text-slate-400 sm:ml-auto dark:text-slate-400">
                {result.total > 0 ? `共 ${result.total} 筆符合` : "尚無符合條件的房屋"}
              </p>
            )}
          </div>
        </form>
        <PromoCarousel />
      </section>
      )}

      {viewMode === "map" && (
        <aside ref={mapAsideRef} className="h-[45dvh] min-h-0 shrink-0 scroll-mt-3 xl:h-auto">
          <div className="h-full">
            <ListingMap
              markers={mapMarkers}
              loading={mapLoading}
              truncated={mapTruncated}
              selectedId={selectedId}
              hoveredId={hoveredId}
              focus={focus}
              initialBounds={mapBounds}
              fitKey={`${(criteria?.districts ?? []).join("|")}|${
                criteria?.bounds ? "bbox" : "all"
              }`}
              visible
              onSelect={setSelectedId}
              onViewportChange={handleViewportChange}
              onViewDetail={setDetailId}
            />
          </div>
        </aside>
      )}

      <div
        className={
          viewMode === "map"
            ? "flex min-h-0 min-w-0 flex-1 flex-col gap-3"
            : "min-w-0 space-y-6"
        }
      >
      {error && (
        <div role="alert" className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700 ring-1 ring-rose-200 dark:bg-rose-500/10 dark:text-rose-300 dark:ring-rose-500/30">
          {error === NETWORK_ERROR ? (
            <>
              <p className="font-semibold">暫時無法載入房源</p>
              <p className="mt-0.5">目前無法取得房源資料，請稍後再試一次。</p>
            </>
          ) : (
            error
          )}
        </div>
      )}

      {viewMode === "list" && !loading && result && criteria && (
        <SearchSummary
          meta={meta}
          criteria={criteria}
          preferences={appliedPreferences}
          overlaps={appliedOverlaps}
        />
      )}

      {viewMode === "list" && (
        <div className="sticky top-0 z-20 flex justify-end bg-surface/90 py-2 backdrop-blur dark:bg-night/90">
          <ViewToggle view={viewMode} onChange={setView} />
        </div>
      )}

      {mapBounds && (
        <p className="text-xs text-slate-500 dark:text-slate-400">
          目前只顯示地圖範圍內的房源。
          <button
            type="button"
            className="ml-2 text-forest underline underline-offset-4 dark:text-cream"
            onClick={clearBounds}
          >
            顯示全部區域
          </button>
        </p>
      )}

      <section
        aria-label="搜尋結果"
        aria-busy={loading}
        className={
          viewMode === "map"
            ? "space-y-4 xl:min-h-0 xl:flex-1 xl:overflow-y-auto xl:pr-1"
            : "space-y-4"
        }
      >
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="font-display text-2xl font-black text-forest dark:text-cream">
            {result ? `找到 ${result.total.toLocaleString()} 筆房源` : "為你尋找好窩"}
          </h2>
          {result && (
            <p className="text-sm text-slate-500 dark:text-slate-400">
              共 <span className="font-semibold text-slate-800 dark:text-slate-100">{result.total}</span> 筆
              {result.rank_meta?.enabled && (
                <span className="ml-2 text-xs text-emerald-700 dark:text-emerald-400">
                  {appliedPreferences.priorities.length > 0
                    ? "已依個人偏好排序"
                    : "依設備符合程度排序"}
                </span>
              )}
              {result.total > result.page_size && (
                <span className="ml-2 text-xs text-slate-400 dark:text-slate-400">
                  第 {result.page} / {totalPages} 頁
                </span>
              )}
            </p>
          )}
        </div>

        <div className="grid">
          {skeletonStage !== "hidden" && (
            <div
              aria-hidden="true"
              className={`col-start-1 row-start-1 transition-opacity duration-300 ${
                skeletonStage === "fade" ? "pointer-events-none opacity-0" : "opacity-100"
              }`}
            >
              <ResultsSkeleton />
            </div>
          )}

          {skeletonStage !== "show" && (
            <div key={resultVersion} className="col-start-1 row-start-1 animate-fade-in space-y-4">
          {result && result.total === 0 && result.relaxations.length > 0 && (
            <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm sm:p-5 dark:border-amber-500/30 dark:bg-amber-500/10">
              <div className="mb-3 flex items-start gap-2">
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={1.8}
                  className="mt-0.5 h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400"
                  aria-hidden="true"
                >
                  <path d="M12 9v4m0 4h.01M10.3 3.9 2.4 18a2 2 0 0 0 1.7 3h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
                <p className="font-medium text-amber-900 dark:text-amber-200">找不到符合必要條件的房屋，可以試試放寬：</p>
              </div>
              <ul className="space-y-2">
                {result.relaxations.map((step) => (
                  <li
                    key={step.kind}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-white/70 px-3 py-2 dark:bg-white/5"
                  >
                    <span className="text-amber-900 dark:text-amber-100">{step.description}</span>
                    <button
                      className="btn bg-amber-600 px-3 py-1.5 text-xs text-white hover:bg-amber-700 dark:hover:bg-amber-500"
                      disabled={loading}
                      onClick={() => applyRelaxation(step)}
                    >
                      同意並重搜
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {result && result.total === 0 && result.relaxations.length === 0 && (
            <div className="card p-10 text-center">
              <div className="mx-auto mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-slate-100 text-slate-400 dark:bg-white/10 dark:text-slate-500">
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={1.8}
                  className="h-5 w-5"
                  aria-hidden="true"
                >
                  <circle cx="11" cy="11" r="7" />
                  <path d="m20 20-3.5-3.5" strokeLinecap="round" />
                </svg>
              </div>
              <p className="font-medium text-slate-800 dark:text-slate-200">沒有符合條件的房屋</p>
              <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">試著放寬租金上限，或減少必要家具／設備。</p>
              <button className="btn btn-ghost mt-4" disabled={loading} onClick={reset}>
                重設條件
              </button>
            </div>
          )}

          {result && result.items.length > 0 && (
            <div
              className={
                viewMode === "map"
                  ? "grid grid-cols-1 gap-4 sm:grid-cols-2"
                  : "grid gap-4 md:grid-cols-2 lg:grid-cols-3"
              }
            >
              {result.items.map((card, index) => (
                <ListingCard
                  key={card.id}
                  card={card}
                  furniture={meta?.furniture ?? {}}
                  amenityLabels={meta?.amenities ?? {}}
                  criteria={criteria}
                  compact={viewMode === "map"}
                  matchOpen={isDesktop && openMatchId === card.id}
                  onToggleMatch={() => toggleMatch(card)}
                  onOpenDetail={() => setDetailId(card.id)}
                  selected={viewMode === "map" && selectedId === card.id}
                  onHover={
                    viewMode === "map"
                      ? (hovering) =>
                          setHoveredId(hovering ? card.id : null)
                      : undefined
                  }
                  onShowOnMap={
                    viewMode === "map" ? () => showOnMap(card.id) : undefined
                  }
                  position={
                    result.rank_meta?.enabled
                      ? (result.page - 1) * result.page_size + index + 1
                      : undefined
                  }
                />
              ))}
            </div>
          )}

          {result && result.total > result.page_size && criteria && (
            <div className="flex items-center justify-center gap-3 pt-2">
              <button
                className="btn btn-ghost px-3 py-1.5"
                disabled={result.page <= 1 || loading}
                onClick={() => searchWith(criteria, result.page - 1)}
              >
                上一頁
              </button>
              <span className="text-sm text-slate-500 dark:text-slate-400">
                第 {result.page} / {totalPages} 頁
              </span>
              <button
                className="btn btn-ghost px-3 py-1.5"
                disabled={result.page * result.page_size >= result.total || loading}
                onClick={() => searchWith(criteria, result.page + 1)}
              >
                下一頁
              </button>
            </div>
          )}
            </div>
          )}
        </div>
      </section>
      </div>
      </div>
      </div>

      <MatchDialog card={dialogCard} onClose={() => setDialogCard(null)} />
      <ListingDetailDialog
        id={detailId}
        onClose={() => setDetailId(null)}
      />
    </div>
  );
}

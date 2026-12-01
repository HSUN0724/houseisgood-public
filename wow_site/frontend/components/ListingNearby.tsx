"use client";

import { useEffect, useMemo, useState } from "react";
import { NearbyMap, type NearbyMapStatus } from "@/components/NearbyMap";
import {
  FACILITY_CATEGORIES,
  NEARBY_RADII,
  categoryOf,
  googleMapsPlaceUrl,
  radiusLabel,
  type NearbyCategory,
} from "@/lib/nearby";
import {
  NIMBY_CATEGORIES,
  loadNimbySites,
  nearbyNimby,
  type NearbyNimby,
  type NimbySite,
} from "@/lib/nimby";
import { formatDistance } from "@/lib/listing-display";
import {
  useNearbyFacilities,
  type NearbyFetcher,
} from "@/lib/use-nearby";

function CategoryIcon({
  category,
  className = "h-4 w-4",
}: {
  category: NearbyCategory;
  className?: string;
}) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      {category.paths.map((path) => (
        <path key={path} d={path} />
      ))}
    </svg>
  );
}

function ExternalIcon({ className = "h-3.5 w-3.5" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      <path d="M7 17 17 7M8 7h9v9" />
    </svg>
  );
}

function formatUpdated(value?: string) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "—"
    : date.toLocaleTimeString("zh-TW", {
      hour: "2-digit",
      minute: "2-digit",
      timeZone: "Asia/Taipei",
    });
}

function ExpandIcon({ className = "h-4 w-4" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      <path d="M8 3H5a2 2 0 0 0-2 2v3" />
      <path d="M16 3h3a2 2 0 0 1 2 2v3" />
      <path d="M8 21H5a2 2 0 0 1-2-2v-3" />
      <path d="M16 21h3a2 2 0 0 0 2-2v-3" />
    </svg>
  );
}

function CloseIcon({ className = "h-4 w-4" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      <path d="m6 6 12 12M18 6 6 18" />
    </svg>
  );
}

export type ListingNearbyProps = {
  listingId: number;
  latitude: number;
  longitude: number;
  approximate?: boolean;
  /** 測試注入用；正式流程使用 Places Nearby Search。 */
  fetcher?: NearbyFetcher;
};

export function ListingNearby({
  listingId,
  latitude,
  longitude,
  approximate = false,
  fetcher,
}: ListingNearbyProps) {
  const {
    category,
    radius,
    facilities,
    loading,
    error,
    selectedId,
    focus,
    selectCategory,
    setRadius,
    selectFacility,
    retry,
  } = useNearbyFacilities({
    listingId,
    center: { lat: latitude, lng: longitude },
    fetcher,
    autoRefreshMs: 300_000,
  });
  const [mapStatus, setMapStatus] = useState<NearbyMapStatus>("loading");
  const [showNimby, setShowNimby] = useState(false);
  const [nimbySites, setNimbySites] = useState<NimbySite[]>([]);
  const [nimbyLoading, setNimbyLoading] = useState(false);
  const [selectedNimby, setSelectedNimby] = useState<NearbyNimby | null>(null);
  const [expanded, setExpanded] = useState(false);

  // 全螢幕地圖時鎖住背景頁面，Esc 或右上角按鈕關閉。
  useEffect(() => {
    if (!expanded) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setExpanded(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = previous;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [expanded]);

  const activeCategory = categoryOf(category);
  const facilitySelected =
    facilities.find((facility) => facility.id === selectedId) ?? null;
  const selected = selectedNimby ?? facilitySelected;

  useEffect(() => {
    if (!showNimby) return;
    if (nimbySites.length > 0) {
      setNimbyLoading(false);
      return;
    }
    let cancelled = false;
    setNimbyLoading(true);
    loadNimbySites()
      .then((sites) => {
        if (cancelled) return;
        setNimbySites(sites);
        setNimbyLoading(false);
      })
      .catch(() => {
        if (!cancelled) setNimbyLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [showNimby, nimbySites.length]);

  const nimby = useMemo(
    () =>
      showNimby
        ? nearbyNimby({ lat: latitude, lng: longitude }, radius, nimbySites)
        : [],
    [showNimby, latitude, longitude, radius, nimbySites]
  );
  const nimbyCounts = NIMBY_CATEGORIES.map((item) => ({
    ...item,
    count: nimby.filter((site) => site.category === item.key).length,
  })).filter((item) => item.count > 0);

  function clearSelection() {
    setSelectedNimby(null);
    selectFacility(null);
  }

  function selectNimby(id: string | null) {
    if (!id) {
      setSelectedNimby(null);
      return;
    }
    setSelectedNimby(nimby.find((site) => site.id === id) ?? null);
    selectFacility(null);
  }

  function pickFacility(id: string | null) {
    setSelectedNimby(null);
    selectFacility(id);
  }

  function changeRadius(next: number) {
    setSelectedNimby(null);
    setRadius(next);
  }

  return (
    <div
      data-testid="nearby-root"
      className={
        expanded
          ? "fixed inset-0 z-[60] flex h-[100dvh] flex-col gap-2 overflow-hidden bg-cream p-3 dark:bg-home-night"
          : "space-y-3"
      }
    >
      {approximate && !expanded && (
        <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs leading-5 text-amber-800 dark:bg-amber-500/10 dark:text-amber-200">
          位置為推估值，周邊機能僅供參考。
        </p>
      )}

      <div className="flex shrink-0 flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
          周邊生活機能
        </h3>
        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-amber-300 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-200">
            <input
              type="checkbox"
              checked={showNimby}
              className="h-3.5 w-3.5 accent-amber-600"
              onChange={(event) => {
                setShowNimby(event.target.checked);
                if (!event.target.checked) setSelectedNimby(null);
              }}
            />
            顯示周邊關注設施
          </label>
          <div
            role="group"
            aria-label="搜尋範圍"
            className="flex items-center gap-1 text-xs"
          >
            <span className="mr-1 text-slate-500 dark:text-slate-400">範圍</span>
            {NEARBY_RADII.map((value) => (
              <button
                key={value}
                type="button"
                aria-pressed={radius === value}
                className={`rounded-full border px-2.5 py-1 font-medium transition ${radius === value
                    ? "border-forest bg-forest text-cream dark:border-forest-soft dark:bg-forest-soft"
                    : "border-forest/15 bg-white/60 text-forest hover:border-forest/40 dark:border-home-night-border dark:bg-home-night-card dark:text-cream"
                  }`}
                onClick={() => changeRadius(value)}
              >
                {radiusLabel(value)}
              </button>
            ))}
          </div>
          {expanded && (
            <button
              type="button"
              aria-label="關閉全螢幕地圖"
              title="關閉全螢幕地圖"
              className="flex h-8 w-8 items-center justify-center rounded-full border border-forest/15 bg-white/60 text-forest shadow-sm transition hover:border-forest/40 hover:bg-cream dark:border-home-night-border dark:bg-home-night-card dark:text-cream dark:hover:bg-white/10"
              onClick={() => setExpanded(false)}
            >
              <CloseIcon />
            </button>
          )}
        </div>
      </div>

      <div
        role="group"
        aria-label="設施分類"
        className={`flex gap-2 overflow-x-auto pb-1 ${expanded ? "shrink-0" : ""
          }`}
      >
        {FACILITY_CATEGORIES.map((item) => {
          const active = category === item.key;
          return (
            <button
              key={item.key}
              type="button"
              aria-pressed={active}
              className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition ${active
                  ? "border-forest bg-forest text-cream dark:border-forest-soft dark:bg-forest-soft"
                  : "border-forest/15 bg-white/60 text-forest hover:border-forest/40 hover:bg-cream dark:border-home-night-border dark:bg-home-night-card dark:text-cream dark:hover:bg-white/10"
                }`}
              onClick={() => selectCategory(item.key)}
            >
              <CategoryIcon category={item} />
              {item.label}
            </button>
          );
        })}
      </div>

      <div
        data-testid="nearby-map-frame"
        className={
          expanded
            ? "relative min-h-0 flex-1 overflow-hidden bg-slate-100 dark:bg-night-card"
            : "relative h-72 overflow-hidden rounded-xl border border-slate-200 bg-slate-100 sm:h-96 dark:border-night-border dark:bg-night-card"
        }
      >
        {!expanded && (
          <button
            type="button"
            aria-label="放大地圖"
            title="放大地圖"
            className="absolute right-3 top-3 z-30 flex h-9 w-9 items-center justify-center rounded-full border border-slate-200 bg-white/95 text-slate-600 shadow-md backdrop-blur transition hover:bg-white hover:text-forest dark:border-night-border dark:bg-night-card/95 dark:text-slate-200 dark:hover:bg-night-card"
            onClick={() => setExpanded(true)}
          >
            <ExpandIcon />
          </button>
        )}

        <NearbyMap
          center={{ lat: latitude, lng: longitude }}
          radius={radius}
          category={category}
          facilities={facilities}
          selectedId={selectedId}
          focus={focus}
          approximate={approximate}
          nimby={nimby}
          selectedNimbyId={selectedNimby?.id ?? null}
          onSelect={pickFacility}
          onSelectNimby={selectNimby}
          onStatus={setMapStatus}
        />

        {mapStatus !== "ready" && (
          <div className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center bg-slate-100/85 px-4 text-center text-sm text-slate-500 dark:bg-night-card/85 dark:text-slate-400">
            {mapStatus === "error"
              ? "地圖載入失敗，請確認網路與 Google Maps 權限。"
              : "地圖載入中…"}
          </div>
        )}

        {selected && (
          <div className="absolute bottom-3 left-3 z-10 w-[min(16rem,calc(100%-1.5rem))] rounded-xl border border-slate-200 bg-white/95 p-3 shadow-lg backdrop-blur dark:border-night-border dark:bg-night-card/95">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-slate-900 dark:text-slate-100">
                  {selected.name}
                </p>
                <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                  {[selected.type ?? activeCategory?.label, selected.detail]
                    .filter(Boolean)
                    .join(" · ")}{" "}
                  · {formatDistance(selected.distance)}
                </p>
              </div>
              <button
                type="button"
                aria-label="關閉設施資訊"
                className="shrink-0 rounded-md px-1 text-slate-400 transition hover:bg-slate-100 hover:text-slate-600 dark:hover:bg-white/10 dark:hover:text-slate-200"
                onClick={clearSelection}
              >
                ×
              </button>
            </div>
            <a
              href={googleMapsPlaceUrl(selected)}
              target="_blank"
              rel="noreferrer"
              className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-emerald-700 hover:underline dark:text-emerald-400"
            >
              在 Google 地圖開啟
              <ExternalIcon />
            </a>
          </div>
        )}
      </div>

      {showNimby && !expanded && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-amber-200 bg-amber-50/70 px-3 py-2 text-xs text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
          <span className="font-semibold">
            周邊關注設施（{radiusLabel(radius)}內）
          </span>
          {nimbyLoading ? (
            <span>載入中…</span>
          ) : nimbyCounts.length === 0 ? (
            <span>沒有找到</span>
          ) : (
            nimbyCounts.map((item) => (
              <span key={item.key}>
                {item.label} {item.count}
              </span>
            ))
          )}
          <span className="text-amber-700/70 dark:text-amber-200/60">
            資料來源：雙北開放資料
          </span>
        </div>
      )}

      <div className={expanded ? "hidden" : undefined}>
        {!category ? (
          <p className="rounded-lg border border-dashed border-slate-200 px-3 py-3 text-center text-xs text-slate-500 dark:border-night-border dark:text-slate-400">
            點選上方分類，查看附近的生活機能。
          </p>
        ) : (
          <div key={category} className="animate-fade-in space-y-2">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                最近的{activeCategory?.label}
              </h4>
              {!loading && !error && facilities.length > 0 && (
                <span className="text-xs text-slate-500 dark:text-slate-400">
                  共 {facilities.length} 間 · 直線距離
                </span>
              )}
            </div>

            {loading ? (
              <ul className="space-y-2" aria-label="設施載入中">
                {[0, 1, 2].map((index) => (
                  <li
                    key={index}
                    className="flex items-center gap-3 rounded-lg border border-slate-200 px-3 py-2.5 dark:border-night-border"
                  >
                    <span className="h-8 w-8 animate-pulse rounded-full bg-slate-100 dark:bg-white/10" />
                    <span className="flex-1 space-y-1.5">
                      <span className="block h-3 w-2/3 animate-pulse rounded bg-slate-100 dark:bg-white/10" />
                      <span className="block h-2.5 w-1/3 animate-pulse rounded bg-slate-100 dark:bg-white/10" />
                    </span>
                  </li>
                ))}
              </ul>
            ) : error ? (
              <div
                role="alert"
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2.5 text-xs text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
              >
                <span>{error}</span>
                <button
                  type="button"
                  className="btn btn-ghost px-2.5 py-1 text-xs"
                  onClick={retry}
                >
                  重新查詢
                </button>
              </div>
            ) : facilities.length === 0 ? (
              <p className="rounded-lg border border-dashed border-slate-200 px-3 py-4 text-center text-xs text-slate-500 dark:border-night-border dark:text-slate-400">
                附近尚未找到相關設施，試試放大搜尋範圍。
              </p>
            ) : (
              <ul className="space-y-2">
                {facilities.map((facility) => {
                  const active = facility.id === selectedId;
                  return (
                    <li key={facility.id}>
                      <div
                        className={`flex items-center gap-1 rounded-lg border pr-1.5 transition ${active
                            ? "border-forest bg-forest/5 dark:border-forest-soft dark:bg-white/10"
                            : "border-slate-200 hover:border-slate-300 dark:border-night-border dark:hover:border-slate-500"
                          }`}
                      >
                        <button
                          type="button"
                          aria-pressed={active}
                          className="flex min-w-0 flex-1 items-center gap-3 px-3 py-2 text-left"
                          onClick={() => pickFacility(facility.id)}
                        >
                          <span
                            className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full ${active
                                ? "bg-forest text-cream dark:bg-forest-soft"
                                : "bg-cream text-forest dark:bg-white/10 dark:text-cream"
                              }`}
                          >
                            {activeCategory && (
                              <CategoryIcon category={activeCategory} />
                            )}
                          </span>
                          <span className="min-w-0 flex-1">
                            <span className="block truncate text-sm font-medium text-slate-900 dark:text-slate-100">
                              {facility.name}
                            </span>
                            <span className="block truncate text-xs text-slate-500 dark:text-slate-400">
                              {facility.detail ??
                                facility.type ??
                                activeCategory?.label}{" "}
                              · {formatDistance(facility.distance)}
                            </span>
                          </span>
                        </button>
                        <a
                          href={googleMapsPlaceUrl(facility)}
                          target="_blank"
                          rel="noreferrer"
                          aria-label={`在 Google 地圖開啟 ${facility.name}`}
                          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md text-slate-400 transition hover:bg-slate-100 hover:text-emerald-700 dark:hover:bg-white/10 dark:hover:text-emerald-400"
                        >
                          <ExternalIcon />
                        </a>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        )}

        <p className="mt-2 text-[11px] text-slate-400 dark:text-slate-500">
          {category === "youbike" ? (
            <>
              資料來源：雙北市政府交通局・資料時間{" "}
              {formatUpdated(
                facilities.find((item) => item.updatedAt)?.updatedAt
              )}
              （每 5 分鐘自動更新）

            </>
          ) : (
            <>
              資料來源：<span translate="no">Google Maps</span>
            </>
          )}
        </p>
      </div>
    </div>
  );
}

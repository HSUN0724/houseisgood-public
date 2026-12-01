"use client";

import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { DistrictMultiSelect } from "@/components/DistrictMultiSelect";
import { FilterSection } from "@/components/FilterSection";
import {
  NecessaryButton,
  RoomSelect,
  TriStateButton,
} from "@/components/FilterButtons";
import { RentRange } from "@/components/RentRange";
import { SearchRanking } from "@/components/SearchRanking";
import {
  BASIC_PREFERENCE_AMENITY_KEYS,
  BASIC_PREFERENCE_FURNITURE_KEYS,
  NECESSARY_AMENITY_KEYS,
} from "@/lib/filter-items";
import { withTypedMax } from "@/lib/rent-range";
import { nextRole, roomFiltersApply, type Form } from "@/lib/search-form";
import type { RankOverlap } from "@/lib/rank-overlaps";
import type {
  Criteria,
  Meta,
  RankMeta,
  SearchPreferences,
} from "@/lib/types";

function usePopover() {
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: PointerEvent) => {
      if (!wrap.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  return { open, setOpen, wrap };
}

function Popover({
  label,
  summary,
  active = false,
  width = "w-[min(26rem,calc(100vw-2rem))]",
  children,
}: {
  label: string;
  summary: string;
  active?: boolean;
  width?: string;
  children: ReactNode;
}) {
  const { open, setOpen, wrap } = usePopover();
  const panel = useRef<HTMLDivElement>(null);
  // 面板從按鈕左緣往右展開；按鈕在畫面右側時（例如手機上右欄的「篩選」）會超出螢幕，
  // 手機瀏覽器就會把整頁縮小重排，看起來篩選列一直在移動。量到會超出就往左推回畫面內。
  const [shift, setShift] = useState(0);
  useLayoutEffect(() => {
    if (!open) return;
    const place = () => {
      const anchor = wrap.current?.getBoundingClientRect();
      const width = panel.current?.offsetWidth ?? 0;
      if (!anchor || !width) return;
      const margin = 16;
      const viewport = document.documentElement.clientWidth;
      const overflow = anchor.left + width - (viewport - margin);
      setShift(Math.max(0, Math.min(overflow, anchor.left - margin)));
    };
    place();
    window.addEventListener("resize", place);
    return () => window.removeEventListener("resize", place);
  }, [open, wrap]);
  return (
    <div ref={wrap} className="relative">
      <span className="label">{label}</span>
      <button
        type="button"
        aria-label={`${label}：${summary}`}
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className={`input flex items-center justify-between gap-2 py-2 text-left text-sm ${
          active
            ? "border-emerald-600 text-slate-900 dark:border-emerald-500 dark:text-slate-100"
            : ""
        }`}
      >
        <span className={`truncate ${active ? "" : "text-slate-400 dark:text-slate-400"}`}>
          {summary}
        </span>
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth={1.8}
          className={`h-4 w-4 shrink-0 text-slate-400 transition-transform ${
            open ? "rotate-180" : ""
          }`}
          aria-hidden="true"
        >
          <path d="m6 9 6 6 6-6" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
      {open && (
        <div
          ref={panel}
          role="dialog"
          aria-label={label}
          style={shift ? { left: -shift } : undefined}
          className={`absolute left-0 top-full z-40 mt-2 max-h-[60vh] overflow-y-auto rounded-2xl border border-slate-200 bg-white p-3 shadow-xl dark:border-night-border dark:bg-night-card ${width}`}
        >
          {children}
        </div>
      )}
    </div>
  );
}

function DistrictControl({
  form,
  onApply,
}: {
  form: Form;
  onApply: (next: Form, clearBounds?: boolean) => void;
}) {
  return (
    <div className="min-w-[13rem] flex-1 xl:max-w-[16rem]">
      <span className="label">行政區</span>
      <DistrictMultiSelect
        value={form.districts}
        onChange={(districts) => {
          // 換行政區就清掉目前地圖範圍，地圖重新框到新的選取。
          onApply({ ...form, city: undefined, districts }, true);
        }}
      />
    </div>
  );
}

function TypePopover({
  form,
  meta,
  onApply,
  onFormChange,
}: {
  form: Form;
  meta: Meta | null;
  onApply: (next: Form) => void;
  onFormChange: (next: Form) => void;
}) {
  const options = Object.entries(meta?.rental_types ?? {});
  const showRooms = roomFiltersApply(form.types);
  const summary =
    form.types.length === 0
      ? "全部類型"
      : form.types
          .map((kind) => meta?.rental_types[String(kind)] ?? String(kind))
          .join("、");

  return (
    <div className="min-w-[10rem]">
    <Popover label="房屋類型" summary={summary} active={form.types.length > 0}>
      <div className="grid grid-cols-2 gap-2">
        {options.map(([kind, label]) => {
          const value = Number(kind);
          const checked = form.types.includes(value);
          return (
            <label key={kind} className={`chip justify-start ${checked ? "chip-on" : ""}`}>
              <input
                type="checkbox"
                className="sr-only"
                checked={checked}
                onChange={() => {
                  const types = checked
                    ? form.types.filter((item) => item !== value)
                    : [...form.types, value];
                  onApply({ ...form, types });
                }}
              />
              {label}
            </label>
          );
        })}
      </div>

      {showRooms && (
        <div className="mt-3 border-t border-slate-100 pt-3 dark:border-white/10">
          <span className="label">格局（僅限整層住家）</span>
          <div className="grid grid-cols-3 gap-2">
            <RoomSelect
              label="臥室"
              unit="房"
              value={form.bedrooms}
              onChange={(value) => onApply({ ...form, bedrooms: value })}
            />
            <RoomSelect
              label="客廳"
              unit="廳"
              value={form.living_rooms}
              onChange={(value) => onApply({ ...form, living_rooms: value })}
            />
            <RoomSelect
              label="衛浴"
              unit="衛"
              value={form.bathrooms}
              onChange={(value) => onApply({ ...form, bathrooms: value })}
            />
          </div>
        </div>
      )}

      {!showRooms && (
        <p className="mt-3 border-t border-slate-100 pt-3 text-xs text-slate-500 dark:border-white/10 dark:text-slate-400">
          格局只適用整層住家；勾選整層住家後即可設定房／廳／衛。
        </p>
      )}
    </Popover>
    </div>
  );
}

export type SearchFilterBarProps = {
  form: Form;
  meta: Meta | null;
  loading: boolean;
  openFilters: Record<string, boolean>;
  onToggleFilter: (key: string) => void;
  rankMeta: RankMeta | null;
  preferences: SearchPreferences;
  draftCriteria: Criteria;
  overlaps: RankOverlap[];
  reranking: boolean;
  /** 套用整份表單；`clearBounds` 用於換行政區時清掉地圖範圍。 */
  onApply: (next: Form, clearBounds?: boolean) => void;
  /** 只同步表單、不重搜（租金上限輸入中）。 */
  onFormChange: (next: Form) => void;
  onReset: () => void;
  resultTotal: number | null;
  onPreferencesChange: (next: SearchPreferences) => void;
  onClearRequired: (key: string) => void;
  /** 列表／地圖切換（由頁面提供，避免兩處各寫一份）。 */
  viewToggle: ReactNode;
};

export function SearchFilterBar({
  form,
  meta,
  loading,
  openFilters,
  onToggleFilter,
  rankMeta,
  preferences,
  draftCriteria,
  overlaps,
  reranking,
  onApply,
  onFormChange,
  onReset,
  resultTotal,
  onPreferencesChange,
  onClearRequired,
  viewToggle,
}: SearchFilterBarProps) {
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
    ...preferenceAmenities.map((item) => form.amenityRoles[item.key] ?? ""),
    ...preferenceFurniture.map((item) => form.roles[item.key] ?? ""),
  ];
  const preferenceCounts = {
    required: preferenceRoles.filter((role) => role === "required").length,
    preferred: preferenceRoles.filter((role) => role === "preferred").length,
  };
  const filterCount =
    necessaryCount +
    preferenceCounts.required +
    preferenceCounts.preferred +
    preferences.priorities.length;
  const filterSummary =
    filterCount === 0 ? "未設定" : `${filterCount} 項條件`;

  function toggleNecessary(key: string) {
    const role = form.amenityRoles[key] ?? "";
    onApply({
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
    onApply({
      ...form,
      [group === "amenities" ? "amenityRoles" : "roles"]: {
        ...roles,
        [key]: role,
      },
    });
  }

  return (
    <div
      role="search"
      aria-label="搜尋條件"
      className="relative z-30 flex flex-wrap items-end gap-3 rounded-2xl border border-forest/10 bg-cream-card p-3 shadow-[0_8px_28px_-20px_rgba(18,61,44,0.25)] dark:border-home-night-border dark:bg-home-night-card"
    >
      <DistrictControl form={form} onApply={onApply} />

      <div className="w-full sm:w-[13rem]">
        <RentRange
          min={form.rent_min}
          max={form.rent_max}
          onApply={(min, max) =>
            onApply({ ...form, rent_min: min, rent_max: max })
          }
          onChangeMax={(nextMax) => {
            const next = withTypedMax(form.rent_min, nextMax);
            // 只更新輸入中的上限；按「套用條件」或「搜尋房屋」才重搜。
            onFormChange({ ...form, rent_min: next.min, rent_max: next.max });
          }}
        />
      </div>

      <TypePopover
        form={form}
        meta={meta}
        onApply={onApply}
        onFormChange={onFormChange}
      />

      <div className="min-w-[8rem]">
      <Popover
        label="篩選"
        summary={filterSummary}
        active={filterCount > 0 || preferences.priorities.length > 0}
        width="w-[min(46rem,calc(100vw-2rem))]"
      >
        <div className="space-y-3">
          <FilterSection
            title="1.哪些設施是一定要有的?"
            hint="不符合的房屋將不會出現在搜尋結果中。"
            required={necessaryCount}
            preferred={0}
            open={openFilters.necessary ?? false}
            onToggle={() => onToggleFilter("necessary")}
          >
            {meta ? (
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
                {necessaryItems.map((item) => (
                  <NecessaryButton
                    key={item.key}
                    label={item.label}
                    active={form.amenityRoles[item.key] === "required"}
                    onClick={() => toggleNecessary(item.key)}
                  />
                ))}
              </div>
            ) : (
              <p className="text-sm text-slate-400 dark:text-slate-500">載入中…</p>
            )}
          </FilterSection>

          <FilterSection
            title="2.你希望房子有哪些設備?"
            hint="按一下是加分，按兩下是必要；必要設備不符合的房屋不會出現。"
            required={preferenceCounts.required}
            preferred={preferenceCounts.preferred}
            open={openFilters.preferences ?? false}
            onToggle={() => onToggleFilter("preferences")}
          >
            {meta ? (
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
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

          <SearchRanking
            rankMeta={rankMeta}
            total={resultTotal ?? 0}
            preferences={preferences}
            criteria={draftCriteria}
            overlaps={overlaps}
            reranking={reranking}
            onPreferencesChange={onPreferencesChange}
            onClearRequired={onClearRequired}
          />
        </div>
      </Popover>
      </div>

      <div className="flex items-center gap-2 pb-0.5 sm:ml-auto">
        {viewToggle}
        <button
          type="button"
          className="btn btn-primary px-4"
          disabled={loading}
          onClick={() => onApply(form)}
        >
          {loading && (
            <span
              className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white/40 border-t-white"
              aria-hidden="true"
            />
          )}
          {loading ? "搜尋中…" : "搜尋房屋"}
        </button>
        <button
          type="button"
          className="btn btn-ghost px-3"
          onClick={onReset}
          disabled={loading}
        >
          清除全部
        </button>
      </div>
    </div>
  );
}

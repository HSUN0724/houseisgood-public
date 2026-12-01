"use client";

import { useEffect, useRef, useState } from "react";
import {
  DndContext,
  DragOverlay,
  KeyboardSensor,
  PointerSensor,
  TouchSensor,
  closestCenter,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragOverEvent,
  type DragStartEvent,
  type Announcements,
  type ScreenReaderInstructions,
} from "@dnd-kit/core";
import { restrictToVerticalAxis } from "@dnd-kit/modifiers";
import {
  SortableContext,
  arrayMove,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import {
  EMPTY_SEARCH_PREFERENCES,
  PRIORITY_OPTIONS,
  applyPriorityOrder,
  hasSearchConditions,
  priorityShare,
  priorityThreshold,
  reorderPriorities,
} from "@/lib/search-rank";
import {
  removePriority,
  syncPriorityThreshold,
  type RankOverlap,
} from "@/lib/rank-overlaps";
import type {
  Criteria,
  PriorityCondition,
  PriorityKey,
  RankMeta,
  SearchPreferences,
} from "@/lib/types";

function weightLabel(count: number, index: number): string {
  return `${Math.round(priorityShare(count, index) * 100)}%`;
}

function priorityLabel(id: string | number): string {
  return (
    PRIORITY_OPTIONS.find((item) => item.key === id)?.label ?? String(id)
  );
}

function medianLabel(
  medians: Record<string, number | null> | undefined,
  key: string,
  suffix: string
): string {
  if (!medians) return "—";
  const value = medians[key];
  return value === null || value === undefined
    ? "資料不足"
    : `${Math.round(value * 100) / 100}${suffix}`;
}

function ScoreHelp({ rankMeta }: { rankMeta: RankMeta | null }) {
  const [hovered, setHovered] = useState(false);
  const [pinned, setPinned] = useState(false);
  const open = hovered || pinned;
  const wrapperRef = useRef<HTMLDivElement>(null);

  function close() {
    setPinned(false);
    setHovered(false);
  }

  useEffect(() => {
    if (!open) return;
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") close();
    }
    function onPointerDown(event: PointerEvent) {
      if (!wrapperRef.current?.contains(event.target as Node)) close();
    }
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("pointerdown", onPointerDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("pointerdown", onPointerDown);
    };
  }, [open]);

  return (
    <div ref={wrapperRef} className="relative">
      <button
        type="button"
        aria-expanded={open}
        className="rounded-md px-1.5 py-1 text-xs font-medium text-slate-500 hover:bg-slate-100 hover:text-slate-700 dark:text-slate-400 dark:hover:bg-white/10 dark:hover:text-slate-200"
        onPointerEnter={(event) => {
          if (event.pointerType === "mouse") setHovered(true);
        }}
        onPointerLeave={(event) => {
          if (event.pointerType === "mouse") setHovered(false);
        }}
        onClick={() => {
          if (pinned) {
            close();
          } else {
            setPinned(true);
          }
        }}
      >
        分數是如何計算的?
      </button>
      {open && (
        <div
          role="region"
          aria-label="分數計算方式"
          className="absolute right-0 top-full z-30 mt-1 w-[min(20rem,calc(100vw-2rem))] rounded-xl border border-slate-200 bg-white p-3 text-left text-[11px] leading-5 text-slate-600 shadow-lg dark:border-white/15 dark:bg-night-card dark:text-slate-300 max-sm:fixed max-sm:inset-x-3 max-sm:bottom-3 max-sm:top-auto max-sm:z-50 max-sm:mt-0 max-sm:max-h-[70dvh] max-sm:w-auto max-sm:overflow-y-auto max-sm:p-4 max-sm:text-xs max-sm:shadow-2xl"
        >
          <div className="mb-2 flex items-center justify-between gap-2 sm:hidden">
            <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">
              分數計算方式
            </p>
            <button
              type="button"
              onClick={close}
              className="min-h-11 rounded-lg px-3 text-sm font-medium text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-white/10"
            >
              關閉
            </button>
          </div>
          <ul className="list-disc space-y-1 pl-4">
            <li>總分 100 分＝設備符合程度 40 分＋你選的租屋條件 60 分。</li>
            <li>設備只算第 2 題選「加分」的項目，「必要」只用來篩選、不加分。</li>
            <li>租屋條件最多 8 項，排越前面比重越高，不能自訂百分比。</li>
            <li>
              數字條件（距離、房間數、樓層）：70% 看有沒有達到門檻，30%
              看比同類房源好多少。
            </li>
            <li>坪數是區間條件：落在選定區間內給滿分，區間外不計分。</li>
            <li>有／沒有條件（電梯、車位）只算符合或未知。</li>
            <li>沒標示的條件，該項以 50% 計分。</li>
            <li>地下室、頂樓加蓋等特殊樓層不適用「喜歡高樓層」，該項 0 分。</li>
            <li>交通距離是直線距離，不是步行距離。</li>
          </ul>
          <p className="mt-2 border-t border-slate-100 pt-2 dark:border-white/10">
            中位數（排名後才有）：房間{" "}
            {medianLabel(rankMeta?.medians, "bedrooms", " 間")}、衛浴{" "}
            {medianLabel(rankMeta?.medians, "bathrooms", " 間")}、樓層比例{" "}
            {medianLabel(rankMeta?.medians, "floor_ratio", "")}、坪數{" "}
            {medianLabel(rankMeta?.medians, "area", " 坪")}；捷運{" "}
            {medianLabel(rankMeta?.medians, "mrt_500", "m")}、公車{" "}
            {medianLabel(rankMeta?.medians, "bus_500", "m")}。
          </p>
        </div>
      )}
    </div>
  );
}

function OverlapNotice({
  overlap,
  onRemovePriority,
  onRemoveRequired,
  onSuggestThreshold,
}: {
  overlap: RankOverlap;
  onRemovePriority: () => void;
  onRemoveRequired: () => void;
  onSuggestThreshold: () => void;
}) {
  return (
    <div
      role="note"
      className="mt-1 w-full rounded-lg border border-amber-200 bg-amber-50/70 px-2.5 py-2 text-[11px] leading-5 text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200"
    >
      <p className="font-semibold">{overlap.title}</p>
      {overlap.provenFacts.length > 0 && (
        <ul className="mt-1 list-disc space-y-0.5 pl-4">
          {overlap.provenFacts.map((fact) => (
            <li key={fact}>{fact}</li>
          ))}
        </ul>
      )}
      {overlap.caveats.length > 0 && (
        <ul className="mt-1 space-y-0.5 text-amber-800/90 dark:text-amber-200/90">
          {overlap.caveats.map((caveat) => (
            <li key={caveat}>{caveat}</li>
          ))}
        </ul>
      )}
      <div className="mt-1.5 flex flex-wrap gap-1.5">
        {overlap.actions.includes("suggest_threshold") &&
          typeof overlap.suggestedThreshold === "number" && (
            <button
              type="button"
              className="rounded-md border border-amber-300 bg-white px-2 py-1 font-medium text-amber-900 hover:bg-amber-100 dark:border-amber-500/40 dark:bg-night-card dark:text-amber-200 dark:hover:bg-amber-500/20"
              onClick={onSuggestThreshold}
            >
              建議設為至少 {overlap.suggestedThreshold}{" "}
              {overlap.priorityKey === "bedrooms"
                ? "房"
                : overlap.priorityKey === "bathrooms"
                  ? "間衛浴"
                  : overlap.priorityKey === "living_rooms"
                    ? "廳"
                    : overlap.label}
            </button>
          )}
        {overlap.actions.includes("remove_required") && (
          <button
            type="button"
            className="rounded-md border border-slate-300 bg-white px-2 py-1 font-medium text-slate-700 hover:bg-slate-100 dark:border-white/20 dark:bg-night-card dark:text-slate-200 dark:hover:bg-white/10"
            onClick={onRemoveRequired}
          >
            移除必要條件
          </button>
        )}
        {overlap.actions.includes("remove_priority") && (
          <button
            type="button"
            className="rounded-md border border-rose-200 bg-white px-2 py-1 font-medium text-rose-700 hover:bg-rose-50 dark:border-rose-500/30 dark:bg-night-card dark:text-rose-300 dark:hover:bg-rose-500/10"
            onClick={onRemovePriority}
          >
            移除這項優先條件
          </button>
        )}
      </div>
    </div>
  );
}

function PriorityItem({
  condition,
  index,
  count,
  criteria,
  onThreshold,
  onSelectThreshold,
  onMove,
  onRemove,
}: {
  condition: PriorityCondition;
  index: number;
  count: number;
  criteria: Criteria | null;
  onThreshold: (value: string) => void;
  onSelectThreshold: (value: string) => void;
  onMove: (direction: -1 | 1) => void;
  onRemove: () => void;
}) {
  const option = PRIORITY_OPTIONS.find((item) => item.key === condition.key);
  const label = option?.label ?? condition.key;
  const threshold = priorityThreshold(condition, criteria ?? undefined);
  const {
    attributes,
    listeners,
    setNodeRef,
    setActivatorNodeRef,
    transform,
    transition,
    isDragging,
  } = useSortable({
    id: condition.key,
    transition: { duration: 200, easing: "cubic-bezier(0.2, 0, 0, 1)" },
  });

  return (
    <li
      ref={setNodeRef}
      style={{
        transform: transform
          ? `translate3d(${transform.x}px, ${transform.y}px, 0)`
          : undefined,
        transition,
      }}
      className={`flex flex-col gap-2 rounded-lg border border-slate-200 bg-white px-2.5 py-2 dark:border-white/10 dark:bg-night-card ${
        isDragging ? "opacity-40" : ""
      }`}
    >
      <div className="flex w-full min-w-0 items-center gap-2">
        <button
          type="button"
          ref={setActivatorNodeRef}
          {...attributes}
          {...listeners}
          title="拖曳調整順序"
          aria-label={`拖曳或使用方向鍵調整${label}順序`}
          className="shrink-0 cursor-grab touch-none select-none rounded px-0.5 text-sm text-slate-400 hover:text-slate-600 active:cursor-grabbing dark:text-slate-500 dark:hover:text-slate-300"
        >
          ⠿
        </button>
        <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-emerald-600 text-[11px] font-semibold text-white">
          {index + 1}
        </span>
        <span className="min-w-0 flex-1 whitespace-nowrap text-sm font-medium text-slate-800 dark:text-slate-100">
          {label}
        </span>
        <span className="shrink-0 rounded-md bg-emerald-50 px-1.5 py-0.5 text-[11px] font-medium text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300">
          {count > 0 ? weightLabel(count, index) : ""}
        </span>
      </div>
      <div className="flex w-full flex-wrap items-center justify-between gap-2">
        {(option?.kind === "quantity" || option?.kind === "floor") && (
          <label className="flex items-center gap-1 text-[11px] text-slate-500 dark:text-slate-400">
            至少
            <input
              type="number"
              min={0}
              max={option.kind === "floor" ? 50 : 20}
              inputMode="numeric"
              className="w-14 rounded-md border border-slate-200 bg-white px-1.5 py-1 text-center text-xs text-slate-800 focus:border-emerald-600 dark:border-white/15 dark:bg-night-soft dark:text-slate-100"
              value={threshold ?? ""}
              onChange={(event) => onThreshold(event.target.value)}
              aria-label={`${label}門檻`}
            />
            {option.key === "high_floor"
              ? "樓"
              : option.key === "bathrooms"
                ? "間"
                : option.key === "living_rooms"
                  ? "廳"
                  : "間"}
          </label>
        )}
        {option?.kind === "distance" && option.thresholds && (
          <label className="flex items-center gap-1 text-[11px] text-slate-500 dark:text-slate-400">
            距離 ≤
            <select
              className="rounded-md border border-slate-200 bg-white px-1.5 py-1 text-xs text-slate-800 focus:border-emerald-600 dark:border-white/15 dark:bg-night-soft dark:text-slate-100"
              value={threshold ?? option.defaultThreshold ?? option.thresholds[0]}
              onChange={(event) => onSelectThreshold(event.target.value)}
              aria-label={`${label}門檻`}
            >
              {option.thresholds.map((value) => (
                <option key={value} value={value}>
                  {value} m
                </option>
              ))}
            </select>
          </label>
        )}
        {option?.kind === "area" && option.thresholds && (
          <label className="flex items-center gap-1 text-[11px] text-slate-500 dark:text-slate-400">
            坪數
            <select
              className="rounded-md border border-slate-200 bg-white px-1.5 py-1 text-xs text-slate-800 focus:border-emerald-600 dark:border-white/15 dark:bg-night-soft dark:text-slate-100"
              value={threshold ?? option.defaultThreshold ?? option.thresholds[0]}
              onChange={(event) => onSelectThreshold(event.target.value)}
              aria-label={`${label}門檻`}
            >
              {option.thresholds.map((value) => (
                <option key={value} value={value}>
                  {option.thresholdLabels?.[value] ?? value}
                </option>
              ))}
            </select>
          </label>
        )}
        <div className="ml-auto flex shrink-0 items-center gap-1">
          <button
            type="button"
            className="rounded-md px-1.5 py-1 text-xs text-slate-500 hover:bg-slate-100 disabled:opacity-30 dark:text-slate-400 dark:hover:bg-white/10"
            onClick={() => onMove(-1)}
            disabled={index === 0}
            aria-label={`${label}往上移`}
          >
            ↑
          </button>
          <button
            type="button"
            className="rounded-md px-1.5 py-1 text-xs text-slate-500 hover:bg-slate-100 disabled:opacity-30 dark:text-slate-400 dark:hover:bg-white/10"
            onClick={() => onMove(1)}
            disabled={index === count - 1}
            aria-label={`${label}往下移`}
          >
            ↓
          </button>
          <button
            type="button"
            className="rounded-md px-1.5 py-1 text-xs text-rose-600 hover:bg-rose-50 dark:text-rose-400 dark:hover:bg-rose-500/10"
            onClick={onRemove}
            aria-label={`移除${label}`}
          >
            移除
          </button>
        </div>
      </div>
    </li>
  );
}

const PRIORITY_ANNOUNCEMENTS: Announcements = {
  onDragStart: ({ active }) =>
    `已拿起「${priorityLabel(active.id)}」。按空白鍵放下，或用方向鍵移動。`,
  onDragOver: ({ active, over }) =>
    over ? `「${priorityLabel(active.id)}」移到「${priorityLabel(over.id)}」的位置。` : undefined,
  onDragEnd: ({ active, over }) =>
    over
      ? `「${priorityLabel(active.id)}」已放到「${priorityLabel(over.id)}」的位置。`
      : `「${priorityLabel(active.id)}」已取消。`,
  onDragCancel: ({ active }) => `已取消移動「${priorityLabel(active.id)}」。`,
};

const PRIORITY_INSTRUCTIONS: ScreenReaderInstructions = {
  draggable: "按空白鍵拿起項目，用方向鍵移動，再按空白鍵放下；也可用往上移、往下移按鈕。",
};

function PriorityOverlay({
  condition,
  index,
  count,
  width,
}: {
  condition: PriorityCondition;
  index: number;
  count: number;
  width: number | null;
}) {
  const option = PRIORITY_OPTIONS.find((item) => item.key === condition.key);
  return (
    <div
      style={{ width: width ?? undefined }}
      className="flex items-center gap-2 rounded-lg border border-emerald-500/40 bg-white px-2.5 py-2 shadow-xl ring-2 ring-emerald-500/20 dark:border-emerald-400/40 dark:bg-night-card"
    >
      <span aria-hidden="true" className="px-0.5 text-sm text-slate-400">
        ⠿
      </span>
      <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-emerald-600 text-[11px] font-semibold text-white">
        {index + 1}
      </span>
      <span className="min-w-0 flex-1 text-sm font-medium text-slate-800 dark:text-slate-100">
        {option?.label ?? condition.key}
      </span>
      <span className="rounded-md bg-emerald-50 px-1.5 py-0.5 text-[11px] font-medium text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300">
        {count > 0 ? weightLabel(count, index) : ""}
      </span>
    </div>
  );
}

export function SearchRanking({
  rankMeta,
  total,
  preferences,
  criteria,
  overlaps,
  reranking,
  onPreferencesChange,
  onClearRequired,
}: {
  rankMeta: RankMeta | null;
  total: number;
  preferences: SearchPreferences;
  criteria: Criteria | null;
  overlaps: RankOverlap[];
  reranking: boolean;
  onPreferencesChange: (preferences: SearchPreferences) => void;
  onClearRequired: (label: string) => void;
}) {
  const selected = new Set(preferences.priorities.map((item) => item.key));
  const count = preferences.priorities.length;
  const [previewKeys, setPreviewKeys] = useState<PriorityKey[] | null>(null);
  const [activeKey, setActiveKey] = useState<PriorityKey | null>(null);
  const [activeWidth, setActiveWidth] = useState<number | null>(null);
  const previewRef = useRef<PriorityKey[] | null>(null);
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 150, tolerance: 8 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates })
  );
  const orderKeys = previewKeys ?? preferences.priorities.map((item) => item.key);
  const conditionByKey = new Map(
    preferences.priorities.map((item) => [item.key, item])
  );
  const activeCondition = activeKey ? conditionByKey.get(activeKey) : undefined;
  const hasFilters = criteria !== null && hasSearchConditions(criteria);
  const available = PRIORITY_OPTIONS.filter((item) => !selected.has(item.key));
  const overlapsForDisplay =
    count > 0 && hasFilters
      ? overlaps.filter((item) => item.severity === "warning")
      : [];

  // 拖曳期間只更新本機預覽順序，放手才寫回 preferences（避免拖曳途中反覆 rerank）。
  function setPreview(keys: PriorityKey[] | null) {
    previewRef.current = keys;
    setPreviewKeys(keys);
  }

  function handleDragStart(event: DragStartEvent) {
    setActiveKey(event.active.id as PriorityKey);
    setActiveWidth(event.active.rect.current.initial?.width ?? null);
    setPreview(preferences.priorities.map((item) => item.key));
  }

  function handleDragOver(event: DragOverEvent) {
    const { active, over } = event;
    if (!over || active.id === over.id) return;
    const current = previewRef.current;
    if (!current) return;
    const from = current.indexOf(active.id as PriorityKey);
    const to = current.indexOf(over.id as PriorityKey);
    if (from < 0 || to < 0) return;
    setPreview(arrayMove(current, from, to));
  }

  function handleDragEnd() {
    const next = previewRef.current;
    setActiveKey(null);
    setActiveWidth(null);
    setPreview(null);
    if (!next) return;
    if (next.every((key, i) => key === preferences.priorities[i]?.key)) return;
    const applied = applyPriorityOrder(preferences, next);
    if (applied !== preferences) onPreferencesChange(applied);
  }

  function handleDragCancel() {
    setActiveKey(null);
    setActiveWidth(null);
    setPreview(null);
  }

  function add(key: PriorityKey) {
    if (count >= 8) return;
    const option = PRIORITY_OPTIONS.find((item) => item.key === key);
    const threshold =
      option?.kind === "boolean"
        ? null
        : priorityThreshold({ key, threshold: null }, criteria ?? undefined);
    onPreferencesChange({
      ...preferences,
      priorities: [...preferences.priorities, { key, threshold }],
    });
  }

  function remove(index: number) {
    onPreferencesChange({
      ...preferences,
      priorities: preferences.priorities.filter((_, i) => i !== index),
    });
  }

  function move(index: number, direction: -1 | 1) {
    onPreferencesChange(
      reorderPriorities(preferences, index, index + direction)
    );
  }

  function changeThreshold(key: PriorityKey, value: string) {
    const parsed =
      value === ""
        ? null
        : Math.min(50, Math.max(0, Math.round(Number(value))));
    const priorities = preferences.priorities.map((item) =>
      item.key === key ? { ...item, threshold: parsed } : item
    );
    onPreferencesChange({ ...preferences, priorities });
  }

  function changeSelectThreshold(key: PriorityKey, value: string) {
    const parsed = Number(value);
    if (!Number.isFinite(parsed)) return;
    const priorities = preferences.priorities.map((item) =>
      item.key === key ? { ...item, threshold: parsed } : item
    );
    onPreferencesChange({ ...preferences, priorities });
  }

  function removeOverlap(overlap: RankOverlap) {
    onPreferencesChange(removePriority(preferences, overlap.priorityKey));
  }

  function suggestOverlapThreshold(overlap: RankOverlap) {
    if (typeof overlap.suggestedThreshold !== "number") return;
    onPreferencesChange(
      syncPriorityThreshold(
        preferences,
        overlap.priorityKey,
        overlap.suggestedThreshold
      )
    );
  }

  return (
    <section id="ranking" aria-label="個人化排序" className="card p-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-emerald-700 dark:text-emerald-400">
            個人化排序
          </p>
          <h2 className="mt-1 text-lg font-semibold text-slate-900 dark:text-slate-100">
            3.你最在意哪些租屋條件？
          </h2>
          <p className="mt-1 text-xs leading-5 text-slate-500 dark:text-slate-400">
            選 1～8 項，排越前面越重要；沒選就只依設備符合程度排序。
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <ScoreHelp rankMeta={rankMeta} />
          {reranking && (
            <span className="inline-flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
              <span
                className="h-3 w-3 animate-spin rounded-full border-2 border-slate-300 border-t-emerald-600 dark:border-white/20 dark:border-t-emerald-400"
                aria-hidden="true"
              />
              更新中
            </span>
          )}
          <button
            type="button"
            className="btn btn-ghost px-3 py-1.5 text-xs"
            onClick={() =>
              onPreferencesChange({ ...EMPTY_SEARCH_PREFERENCES, priorities: [] })
            }
            disabled={count === 0}
          >
            清除優先條件
          </button>
        </div>
      </div>

      <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50/70 p-3 dark:border-white/10 dark:bg-white/5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs font-medium text-slate-700 dark:text-slate-200">
            已選 {count} / 8 項
          </p>
          <p className="text-[11px] text-slate-500 dark:text-slate-400">
            本次候選 {total.toLocaleString()} 筆
            {rankMeta
              ? `；其中 ${(rankMeta.unknown_total ?? 0).toLocaleString()} 筆有未知優先條件`
              : ""}
          </p>
        </div>

        {count === 0 ? (
          <p className="mt-2 text-xs leading-5 text-slate-500 dark:text-slate-400">
            尚未選擇優先條件。加入 1～8 項後，才會把生活優先偏好計入 60 分。
          </p>
        ) : (
          <DndContext
            sensors={sensors}
            collisionDetection={closestCenter}
            modifiers={[restrictToVerticalAxis]}
            onDragStart={handleDragStart}
            onDragOver={handleDragOver}
            onDragEnd={handleDragEnd}
            onDragCancel={handleDragCancel}
            accessibility={{
              announcements: PRIORITY_ANNOUNCEMENTS,
              screenReaderInstructions: PRIORITY_INSTRUCTIONS,
            }}
          >
            <SortableContext
              items={orderKeys}
              strategy={verticalListSortingStrategy}
            >
              <ol className="mt-3 space-y-2">
                {orderKeys.map((key, index) => {
                  const condition = conditionByKey.get(key);
                  if (!condition) return null;
                  return (
                    <PriorityItem
                      key={key}
                      condition={condition}
                      index={index}
                      count={count}
                      criteria={criteria}
                      onThreshold={(value) => changeThreshold(key, value)}
                      onSelectThreshold={(value) =>
                        changeSelectThreshold(key, value)
                      }
                      onMove={(direction) => move(index, direction)}
                      onRemove={() => remove(index)}
                    />
                  );
                })}
              </ol>
            </SortableContext>
            <DragOverlay
              dropAnimation={{
                duration: 250,
                easing: "cubic-bezier(0.2, 0, 0, 1)",
              }}
            >
              {activeCondition ? (
                <PriorityOverlay
                  condition={activeCondition}
                  index={orderKeys.indexOf(activeCondition.key)}
                  count={count}
                  width={activeWidth}
                />
              ) : null}
            </DragOverlay>
          </DndContext>
        )}

        {overlapsForDisplay.length > 0 && (
          <div className="mt-3 space-y-2 border-t border-slate-200 pt-3 dark:border-white/10">
            <p className="text-xs font-semibold text-amber-800 dark:text-amber-300">
              重疊提醒
            </p>
            {overlapsForDisplay.map((overlap) => (
              <OverlapNotice
                key={overlap.id}
                overlap={overlap}
                onRemovePriority={() => removeOverlap(overlap)}
                onRemoveRequired={() =>
                  onClearRequired(overlap.requiredKey ?? overlap.label)
                }
                onSuggestThreshold={() => suggestOverlapThreshold(overlap)}
              />
            ))}
          </div>
        )}

        {count > 0 && !hasFilters && (
          <p className="mt-2 text-[11px] text-amber-700 dark:text-amber-400">
            目前搜尋沒有篩選條件，會維持預設排序；先設定租屋條件再排名。
          </p>
        )}
      </div>

      <div className="mt-4">
        <p className="text-xs font-medium text-slate-700 dark:text-slate-200">
          可加入的優先條件
        </p>
        <div className="mt-2 flex flex-wrap gap-2">
          {count >= 8 ? (
            <span className="text-xs text-slate-400">已選滿 8 項</span>
          ) : (
            available.map((option) => (
              <button
                key={option.key}
                type="button"
                className="chip text-xs disabled:cursor-not-allowed disabled:opacity-40"
                onClick={() => add(option.key)}
                disabled={count >= 8}
                title={option.hint}
              >
                ＋ {option.label}
              </button>
            ))
          )}
        </div>
      </div>
    </section>
  );
}

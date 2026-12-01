"use client";

import Image from "next/image";
import Link from "next/link";
import { useState } from "react";
import { api, getCachedUser } from "@/lib/api";
import { buildCardMatchLines, summarizeLine } from "@/lib/card-match";
import { toggleCompareId, useCompareIds } from "@/lib/compare";
import { Toast, useToast } from "@/components/Toast";
import { MatchDetails } from "@/components/MatchDetails";
import type { Card, Criteria } from "@/lib/types";

function formatNearDistance(distance: number) {
  return distance >= 1000
    ? `${(distance / 1000).toFixed(1)} 公里`
    : `${distance} 公尺`;
}

function MatchLine({
  label,
  items,
  tone,
  compact = false,
}: {
  label: string;
  items: string[];
  tone: "positive" | "negative";
  compact?: boolean;
}) {
  if (items.length === 0) return null;
  return (
    <p
      className={`truncate ${
        compact ? "text-[11px] leading-4" : "text-xs leading-5"
      } ${
        tone === "positive"
          ? "text-emerald-800 dark:text-emerald-300"
          : "text-amber-800 dark:text-amber-300"
      }`}
      title={`${label}：${items.join("、")}`}
    >
      <span className="font-semibold">{label}：</span>
      {summarizeLine(items)}
    </p>
  );
}

export function ListingCard({
  card,
  furniture,
  amenityLabels,
  position,
  onFavoriteChange,
  favorited,
  selection,
  criteria,
  matchOpen = false,
  onToggleMatch,
  onOpenDetail,
  selected = false,
  onHover,
  onShowOnMap,
  compact = false,
}: {
  card: Card;
  furniture: Record<string, string>;
  amenityLabels?: Record<string, string>;
  position?: number;
  onFavoriteChange?: (id: number, added: boolean) => void;
  favorited?: boolean;
  selection?: {
    selected: boolean;
    disabled?: boolean;
    onToggle: () => void;
    label: string;
  };
  criteria?: Criteria | null;
  matchOpen?: boolean;
  onToggleMatch?: () => void;
  onOpenDetail?: () => void;
  /** 地圖模式下與標記同步的選取狀態。 */
  selected?: boolean;
  onHover?: (hovering: boolean) => void;
  /** 地圖模式用的縮小版卡片；不影響列表模式。 */
  compact?: boolean;
  onShowOnMap?: () => void;
}) {
  const [saved, setSaved] = useState(favorited ?? false);
  const [message, setMessage] = useState("");
  const [imageFailed, setImageFailed] = useState(false);
  const { toast, showToast } = useToast();
  const compareIds = useCompareIds();
  const inCompare = compareIds.includes(card.id);
  const matchLines = buildCardMatchLines(card, criteria, {
    amenities: amenityLabels ?? {},
    furniture,
  });
  const matchId = `match-${card.id}`;
  const hasRank = Boolean(
    card.rank &&
      typeof card.rank === "object" &&
      (card.rank.basic || card.rank.priority)
  );
  const rankScore =
    typeof card.rank?.final_score === "number" ? card.rank.final_score : null;

  async function toggleFavorite() {
    if (!getCachedUser()) {
      setMessage("請先登入");
      return;
    }
    try {
      if (saved) {
        await api(`/api/favorites/${card.id}`, { method: "DELETE" });
      } else {
        await api(`/api/favorites/${card.id}`, { method: "PUT" });
      }
      setSaved(!saved);
      onFavoriteChange?.(card.id, !saved);
      setMessage("");
    } catch (error) {
      setMessage((error as Error).message);
    }
  }

  function addToCompare() {
    const ids = toggleCompareId(card.id);
    showToast(ids.includes(card.id) ? "已加入比較（最多 4 間）" : "已從比較移除");
  }

  const hasPhotos = card.image_count !== 0;
  const nearLabels = card.near_places?.length
    ? card.near_places.map(
        (item) =>
          `距${item.name}${item.approximate ? "約" : ""} ${formatNearDistance(
            item.distance_m
          )}`
      )
    : card.near_place_name && card.near_place_distance_m != null
      ? [
          `距${card.near_place_name}${card.near_place_approximate ? "約" : ""} ${formatNearDistance(
            card.near_place_distance_m
          )}`,
        ]
      : [];
  const actionClass = compact
    ? "px-2 py-1 text-[11px]"
    : "px-2.5 py-1.5 text-xs";

  return (
    <>
      <article
        className={`group flex flex-col overflow-hidden border bg-white shadow-sm transition duration-200 hover:-translate-y-0.5 hover:shadow-md dark:bg-night-card dark:shadow-none ${
          compact ? "rounded-xl" : "rounded-2xl"
        } ${
          selected
            ? "border-emerald-500 ring-2 ring-emerald-500/40 dark:border-emerald-400"
            : "border-slate-200/80 hover:border-slate-300 dark:border-night-border dark:hover:border-slate-600"
        }`}
        onMouseEnter={onHover ? () => onHover(true) : undefined}
        onMouseLeave={onHover ? () => onHover(false) : undefined}
        onClick={
          onShowOnMap
            ? (event) => {
                // 卡片內既有的連結與按鈕維持原本行為。
                if ((event.target as HTMLElement).closest("a,button,input,label")) {
                  return;
                }
                onShowOnMap();
              }
            : undefined
        }
      >
        <div
          className={`relative overflow-hidden bg-slate-100 dark:bg-white/5 ${
            compact ? "aspect-[5/3]" : "aspect-[4/3]"
          }`}
        >
          <Link
            href={`/listing/${card.id}`}
            className="block h-full w-full"
            aria-label={card.title ?? `查看刊登 ${card.id}`}
            onClick={
              onOpenDetail
                ? (event) => {
                    event.preventDefault();
                    onOpenDetail();
                  }
                : undefined
            }
          >
            {card.image_url && !imageFailed ? (
              <Image
                src={card.image_url}
                alt={card.title ?? "房屋照片"}
                fill
                sizes="(min-width: 1024px) 33vw, (min-width: 768px) 50vw, 100vw"
                loading="lazy"
                onError={() => setImageFailed(true)}
                className="object-cover transition duration-300 group-hover:scale-[1.03]"
              />
            ) : (
              <div className="flex h-full flex-col items-center justify-center gap-2 bg-gradient-to-br from-slate-100 to-slate-200 text-slate-400 dark:from-white/[0.07] dark:to-white/[0.02] dark:text-slate-400">
                <span className="flex h-12 w-12 items-center justify-center rounded-full bg-white/70 dark:bg-white/10">
                  <svg
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth={1.5}
                    className="h-6 w-6"
                    aria-hidden="true"
                  >
                    <path d="M3 10.5 12 3l9 7.5" strokeLinecap="round" strokeLinejoin="round" />
                    <path d="M5.5 9.5V20h13V9.5" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                </span>
                <span className="text-xs font-medium">沒有照片</span>
              </div>
            )}
          </Link>

          {selection && (
            <label
              className={`absolute bottom-3 left-3 z-10 flex items-center gap-1.5 rounded-lg bg-white/95 px-2 py-1.5 text-xs font-medium text-slate-700 shadow-sm backdrop-blur dark:bg-night-card/95 dark:text-slate-200 ${
                selection.disabled ? "opacity-60" : "cursor-pointer"
              }`}
            >
              <input
                type="checkbox"
                className="h-3.5 w-3.5 accent-emerald-600 disabled:cursor-not-allowed"
                checked={selection.selected}
                disabled={selection.disabled}
                onChange={selection.onToggle}
                aria-label={selection.label}
              />
              選取比較
            </label>
          )}

          {card.rental_type && (
            <span
              className={`absolute rounded-full bg-white/90 font-medium text-slate-700 shadow-sm backdrop-blur ${
                compact
                  ? "left-2 top-2 px-2 py-0.5 text-[10px]"
                  : "left-3 top-3 px-2.5 py-1 text-xs"
              }`}
            >
              {card.rental_type}
            </span>
          )}
          {card.renovation && (
            <span
              className="absolute bottom-3 right-3 rounded-full bg-white/90 px-2.5 py-1 text-xs font-medium text-slate-700 shadow-sm backdrop-blur"
              title="依刊登照片推估，僅供參考"
            >
              {card.renovation.label}
            </span>
          )}
          {card.delisted ? (
            <span
              className={`absolute rounded-full bg-slate-800/90 font-medium text-white shadow-sm ${
                compact
                  ? "right-2 top-2 px-2 py-0.5 text-[10px]"
                  : "right-3 top-3 px-2.5 py-1 text-[11px]"
              }`}
            >
              已下架
            </span>
          ) : (
            hasPhotos &&
            !card.inferred && (
              <span
                className={`absolute rounded-full bg-amber-500/95 font-medium text-white shadow-sm ${
                  compact
                    ? "right-2 top-2 px-2 py-0.5 text-[10px]"
                    : "right-3 top-3 px-2.5 py-1 text-[11px]"
                }`}
              >
                {card.source === "landlord"
                  ? card.analysis_status === "failed" ? "家具辨識失敗" : "家具待辨識"
                  : "家具未推論"}
              </span>
            )
          )}
        </div>

        <div
          className={`flex flex-1 flex-col ${
            compact ? "gap-1.5 p-3" : "gap-2 p-4"
          }`}
        >
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <div className="flex items-baseline gap-2">
              <span
                className={`font-bold tracking-tight text-emerald-800 dark:text-emerald-400 ${
                  compact ? "text-lg" : "text-xl"
                }`}
              >
                ${card.rent.toLocaleString()}
              </span>
              <span className="text-xs text-slate-500 dark:text-slate-400">/ 月</span>
              <span className="text-xs text-slate-500 dark:text-slate-400">
                {card.district}
              </span>
            </div>
            {rankScore !== null && (
              <span className="inline-flex items-center gap-1 rounded-md bg-emerald-50 px-1.5 py-0.5 text-[11px] font-semibold text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300">
                {position !== undefined ? `第 ${position} 名 · ` : ""}
                推薦 {rankScore.toFixed(2)}
              </span>
            )}
          </div>

          <Link
            href={`/listing/${card.id}`}
            className={`truncate font-semibold leading-snug text-slate-900 transition hover:text-emerald-800 dark:text-slate-100 dark:hover:text-emerald-400 ${
              compact ? "text-sm" : ""
            }`}
            title={card.title ?? `刊登 ${card.id}`}
            onClick={
              onOpenDetail
                ? (event) => {
                    event.preventDefault();
                    onOpenDetail();
                  }
                : undefined
            }
          >
            {card.title ?? `刊登 ${card.id}`}
          </Link>

          {nearLabels.length > 0 && (
            <div className="space-y-0.5">
              {nearLabels.map((label, index) => (
                <p
                  key={`${label}-${index}`}
                  className="text-[11px] font-medium text-sky-700 dark:text-sky-400"
                  title="直線距離，依刊登地址定位，僅供參考"
                >
                  {label}
                </p>
              ))}
            </div>
          )}

          <MatchLine
            label="必要條件符合"
            items={matchLines.required}
            tone="positive"
            compact={compact}
          />
          <MatchLine
            label="加分偏好符合"
            items={matchLines.preferred}
            tone="positive"
            compact={compact}
          />
          <MatchLine
            label="生活優先符合"
            items={matchLines.priority}
            tone="positive"
            compact={compact}
          />
          <MatchLine
            label="不符合"
            items={matchLines.unmatched}
            tone="negative"
            compact={compact}
          />

          {onToggleMatch && hasRank && (
            <button
              type="button"
              className="w-fit text-left text-[11px] font-medium text-slate-500 underline-offset-2 hover:text-emerald-700 hover:underline dark:text-slate-400 dark:hover:text-emerald-400"
              aria-expanded={matchOpen}
              aria-controls={matchId}
              onClick={onToggleMatch}
            >
              {matchOpen ? "收合匹配詳情" : "查看匹配詳情"}
            </button>
          )}

          <div
            className={`mt-auto flex flex-wrap items-center border-t border-slate-100 dark:border-white/10 ${
              compact ? "gap-1.5 pt-2" : "gap-2 pt-3"
            }`}
          >
            <button
              className={`btn ${actionClass} ${
                saved
                  ? "border-emerald-200 bg-emerald-50 text-emerald-800 hover:bg-emerald-100 dark:border-emerald-500/30 dark:bg-emerald-500/15 dark:text-emerald-300 dark:hover:bg-emerald-500/25"
                  : "btn-ghost"
              }`}
              aria-pressed={saved}
              onClick={toggleFavorite}
            >
              {saved ? "已收藏" : "收藏"}
            </button>
            <button
              className={`btn ${actionClass} ${
                inCompare ? "btn-soft" : "btn-ghost"
              } ${card.delisted ? "cursor-not-allowed opacity-50" : ""}`}
              aria-pressed={inCompare}
              aria-label={inCompare ? "已加入比較，點擊移除" : "加入比較"}
              disabled={card.delisted}
              title={card.delisted ? "已下架的刊登無法比較" : undefined}
              onClick={addToCompare}
            >
              {inCompare ? "已比較" : "＋ 比較"}
            </button>
            {onShowOnMap && (
              <button
                type="button"
                className={`btn btn-ghost ${actionClass}`}
                onClick={onShowOnMap}
              >
                在地圖上查看
              </button>
            )}
            {onOpenDetail ? (
              <button
                type="button"
                className={`btn btn-primary ml-auto ${actionClass}`}
                onClick={onOpenDetail}
              >
                查看詳情
              </button>
            ) : (
              <a
                href={`/listing/${card.id}`}
                target="_blank"
                rel="noreferrer"
                className={`btn btn-primary ml-auto ${actionClass}`}
              >
                查看詳情
              </a>
            )}
          </div>

          {message && (
            <p role="alert" className="text-xs text-rose-600 dark:text-rose-400">
              {message}
            </p>
          )}
        </div>

        {matchOpen && (
          <div
            id={matchId}
            className={`border-t border-slate-100 bg-slate-50/60 dark:border-white/10 dark:bg-white/5 ${
              compact ? "p-3" : "p-4"
            }`}
          >
            <MatchDetails card={card} />
          </div>
        )}
      </article>
      <Toast message={toast} />
    </>
  );
}

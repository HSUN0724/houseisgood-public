"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import {
  api,
  getCachedUser,
  subscribeSession,
} from "@/lib/api";
import type { Card } from "@/lib/types";

function tagsOf(card: Card): string[] {
  const tags: string[] = [];
  if (card.rental_type) tags.push(card.rental_type);
  if (card.bedrooms) {
    tags.push(
      card.living_rooms
        ? `${card.bedrooms}房${card.living_rooms}廳`
        : `${card.bedrooms}房`
    );
  }
  if (card.mrt_distance_m !== null && card.mrt_distance_m <= 500) {
    tags.push("近捷運");
  }
  if (card.amenities.includes("has_balcony")) tags.push("有陽台");
  else if (card.amenities.includes("has_elevator")) tags.push("有電梯");
  return tags.slice(0, 3);
}

function Heart({ filled }: { filled: boolean }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill={filled ? "currentColor" : "none"}
      stroke="currentColor"
      strokeWidth={1.8}
      className="h-5 w-5"
      aria-hidden="true"
    >
      <path
        d="M12 20s-7-4.35-7-9a4 4 0 0 1 7-2.65A4 4 0 0 1 19 11c0 4.65-7 9-7 9Z"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function HomeListingRail({ cards }: { cards: Card[] | null }) {
  const rail = useRef<HTMLDivElement>(null);
  const user = useSyncExternalStore(subscribeSession, getCachedUser, () => null);
  const [saved, setSaved] = useState<Record<number, boolean>>({});

  // 已收藏的房源要顯示實心愛心，登入後才問後端。
  useEffect(() => {
    if (!user) return;
    let active = true;
    api<{ items: Card[] }>("/api/favorites")
      .then((data) => {
        if (active) {
          setSaved(
            Object.fromEntries(data.items.map((item) => [item.id, true]))
          );
        }
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [user]);

  async function toggleFavorite(card: Card) {
    if (!getCachedUser()) {
      window.location.href = "/login";
      return;
    }
    const next = !saved[card.id];
    try {
      await api(`/api/favorites/${card.id}`, {
        method: next ? "PUT" : "DELETE",
      });
      setSaved((current) => ({ ...current, [card.id]: next }));
    } catch {
      // 收藏失敗不影響逛房源，維持原狀即可。
    }
  }

  function scroll(direction: number) {
    const element = rail.current;
    if (!element) return;
    element.scrollBy({
      left: direction * element.clientWidth * 0.8,
      behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches
        ? "auto"
        : "smooth",
    });
  }

  if (cards === null) {
    return (
      <div className="mt-5 grid grid-cols-2 gap-4 sm:grid-cols-4" aria-hidden="true">
        {Array.from({ length: 4 }).map((_, index) => (
          <div key={index}>
            <div className="aspect-[4/3] animate-pulse rounded-2xl bg-forest/10 dark:bg-white/10" />
            <div className="mt-3 h-4 w-2/3 animate-pulse rounded bg-forest/10 dark:bg-white/10" />
            <div className="mt-2 h-5 w-1/2 animate-pulse rounded bg-forest/10 dark:bg-white/10" />
          </div>
        ))}
      </div>
    );
  }

  if (cards.length === 0) return null;

  return (
    <div className="relative mt-5">
      <div
        ref={rail}
        className="flex snap-x snap-mandatory gap-4 overflow-x-auto pb-2 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
      >
        {cards.map((card) => (
          <article
            key={card.id}
            className="w-[78%] shrink-0 snap-start rounded-2xl bg-white/70 p-2 shadow-[0_10px_30px_-22px_rgba(18,61,44,0.5)] sm:w-[calc((100%-1rem)/2)] md:w-[calc((100%-3rem)/4)] dark:bg-home-night-card dark:shadow-none"
          >
            <div className="relative overflow-hidden rounded-xl bg-forest/10 dark:bg-white/5">
              <Link
                href={`/listing/${card.id}`}
                className="relative block aspect-[4/3]"
                aria-label={card.title ?? `查看 ${card.district} 的房源`}
              >
                {card.image_url ? (
                  <Image
                    src={card.image_url}
                    alt={card.title ?? `${card.district} 房源照片`}
                    fill
                    sizes="(min-width: 768px) 25vw, (min-width: 640px) 50vw, 78vw"
                    loading="lazy"
                    className="object-cover transition duration-300 hover:scale-[1.03]"
                  />
                ) : (
                  <span className="flex h-full items-center justify-center text-xs text-forest/50 dark:text-cream/50">
                    沒有照片
                  </span>
                )}
              </Link>
              <button
                type="button"
                aria-label={saved[card.id] ? "取消收藏" : "收藏"}
                aria-pressed={saved[card.id] ?? false}
                onClick={() => void toggleFavorite(card)}
                className={`absolute right-2.5 top-2.5 flex h-9 w-9 items-center justify-center rounded-full bg-black/25 backdrop-blur transition hover:bg-black/40 ${
                  saved[card.id] ? "text-rose-400" : "text-white"
                }`}
              >
                <Heart filled={saved[card.id] ?? false} />
              </button>
              <div className="pointer-events-none absolute inset-x-2.5 bottom-2.5 flex flex-wrap gap-1">
                {tagsOf(card).map((tag) => (
                  <span
                    key={tag}
                    className="rounded-full bg-cream/95 px-2 py-0.5 text-[11px] font-medium text-forest"
                  >
                    {tag}
                  </span>
                ))}
              </div>
            </div>
            <div className="px-1.5 pb-1 pt-2.5">
              <p className="text-sm font-bold text-forest dark:text-cream">
                {card.district}
              </p>
              <p className="mt-0.5 text-lg font-black leading-tight text-forest dark:text-cream">
                NT$ {card.rent.toLocaleString()}
                <span className="ml-1 text-[11px] font-medium text-forest/60 dark:text-cream/60">
                  / 月
                </span>
              </p>
            </div>
          </article>
        ))}
      </div>

      <button
        type="button"
        aria-label="上一批房源"
        onClick={() => scroll(-1)}
        className="absolute -left-3 top-[34%] hidden h-10 w-10 items-center justify-center rounded-full bg-white text-forest shadow-md transition hover:scale-105 sm:flex dark:bg-home-night-card dark:text-cream"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} className="h-4 w-4" aria-hidden="true">
          <path d="m15 6-6 6 6 6" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
      <button
        type="button"
        aria-label="下一批房源"
        onClick={() => scroll(1)}
        className="absolute -right-3 top-[34%] hidden h-10 w-10 items-center justify-center rounded-full bg-white text-forest shadow-md transition hover:scale-105 sm:flex dark:bg-home-night-card dark:text-cream"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} className="h-4 w-4" aria-hidden="true">
          <path d="m9 6 6 6-6 6" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
    </div>
  );
}

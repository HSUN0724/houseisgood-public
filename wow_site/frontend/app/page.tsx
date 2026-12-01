"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { HomeDistrictPicker } from "@/components/HomeDistrictPicker";
import { HomeListingRail } from "@/components/HomeListingRail";
import { useSearch } from "@/components/SearchProvider";
import { api } from "@/lib/api";
import { matchDistrict } from "@/lib/district-match";
import { HOME_DISTRICTS } from "@/lib/districts-by-city";
import { buildSearchHref } from "@/lib/search-url";
import type { Card, SearchResponse } from "@/lib/types";

const STEPS: { label: string; description: string; icon: ReactNode }[] = [
  {
    label: "選地區",
    description: "先告訴我們你想住的地方",
    icon: (
      <svg
        viewBox="0 0 32 32"
        fill="none"
        stroke="currentColor"
        strokeWidth={1.7}
        className="h-8 w-8"
        aria-hidden="true"
      >
        <path d="M4 8.5 12 5l8 3.5L28 5v21l-8 3.5L12 26l-8 3.5v-21Z" strokeLinejoin="round" />
        <path d="M12 5v21M20 8.5V29" strokeLinejoin="round" />
        <circle cx="16" cy="13.5" r="2.4" />
        <path d="M16 22v-3" strokeLinecap="round" />
      </svg>
    ),
  },
  {
    label: "看推薦房源",
    description: "為你找到符合的優質房源",
    icon: (
      <svg
        viewBox="0 0 32 32"
        fill="none"
        stroke="currentColor"
        strokeWidth={1.7}
        className="h-8 w-8"
        aria-hidden="true"
      >
        <path d="m5 14 11-9 11 9" strokeLinecap="round" strokeLinejoin="round" />
        <path d="M8 12v15h16V12" strokeLinecap="round" strokeLinejoin="round" />
        <path d="M13 27v-7h6v7" strokeLinecap="round" strokeLinejoin="round" />
        <path d="M22 8V4h3v6" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    ),
  },
  {
    label: "比較並收藏",
    description: "輕鬆比較，收藏喜歡的房子",
    icon: (
      <svg
        viewBox="0 0 32 32"
        fill="none"
        stroke="currentColor"
        strokeWidth={1.7}
        className="h-8 w-8"
        aria-hidden="true"
      >
        <path
          d="M4 10a2 2 0 0 1 2-2h6l3 3h11a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V10Z"
          strokeLinejoin="round"
        />
        <path
          d="M16 24s-4-2.6-4-5.4a2.4 2.4 0 0 1 4-1.6 2.4 2.4 0 0 1 4 1.6c0 2.8-4 5.4-4 5.4Z"
          strokeLinejoin="round"
        />
      </svg>
    ),
  },
];

export default function LandingPage() {
  const { meta, loadMeta } = useSearch();
  const router = useRouter();
  const [place, setPlace] = useState("");
  const [hint, setHint] = useState("");
  const [cards, setCards] = useState<Card[] | null>(null);
  const [recommendationError, setRecommendationError] = useState(false);
  const [recommendationRequest, setRecommendationRequest] = useState(0);

  // 首頁的奶油色底與全寬 hero 只在這一頁生效。
  useEffect(() => {
    document.body.classList.add("home");
    return () => document.body.classList.remove("home");
  }, []);

  useEffect(() => {
    loadMeta();
    setCards(null);
    setRecommendationError(false);
    let active = true;
    api<SearchResponse>("/api/search", {
      method: "POST",
      body: JSON.stringify({ page: 1, page_size: 8, renovation_tiers: ["standard"] }),
    })
      .then((data) => {
        if (active) setCards(data.items);
      })
      .catch(() => {
        if (active) { setCards([]); setRecommendationError(true); }
      });
    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [recommendationRequest]);

  function submit(event: FormEvent) {
    event.preventDefault();
    const value = place.trim();
    if (!value) {
      router.push("/search");
      return;
    }
    const district = matchDistrict(value, meta?.districts ?? HOME_DISTRICTS);
    if (!district) {
      setHint(
        meta
          ? "找不到這個行政區，請從清單選一個，例如：中山區、信義區"
          : "行政區清單載入中，請稍候再試"
      );
      return;
    }
    setHint("");
    router.push(buildSearchHref({ districts: [district], rentMax: null, types: [] }));
  }

  return (
    <div className="relative -mt-6">
      <section
        className="home-hero home-main-hero relative z-20 text-center"
        aria-labelledby="home-title"
      >
        <div className="relative mx-auto max-w-[56rem]">
          <h1
            id="home-title"
            className="font-display text-4xl font-black leading-[1.2] tracking-tight text-forest sm:text-6xl sm:leading-[1.15] lg:text-7xl dark:text-cream"
          >
            挖到適合你的家
          </h1>
          <p className="mx-auto mt-4 max-w-md text-sm leading-6 text-forest/75 sm:mt-5 sm:text-lg dark:text-cream/75">
            先告訴我們你想住哪裡，其他條件等等再慢慢選。
          </p>

          <form onSubmit={submit} className="relative mx-auto mt-7 w-full max-w-[56rem] sm:mt-9">
            <div className="flex items-center gap-2 rounded-[1.75rem] border border-white/60 bg-white/95 p-2 shadow-[0_18px_50px_-18px_rgba(18,61,44,0.5)] backdrop-blur dark:border-white/10 dark:bg-home-night-card/95">
              <div className="flex min-w-0 flex-1 items-center gap-3 px-3 sm:px-4">
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={1.8}
                  className="h-5 w-5 shrink-0 text-forest/70 dark:text-cream/70"
                  aria-hidden="true"
                >
                  <path
                    d="M12 21s7-6.1 7-11a7 7 0 1 0-14 0c0 4.9 7 11 7 11Z"
                    strokeLinejoin="round"
                  />
                  <circle cx="12" cy="10" r="2.5" />
                </svg>
                <label htmlFor="home-place" className="sr-only">
                  想住哪裡
                </label>
                <HomeDistrictPicker value={place} districts={meta?.districts ?? []}
                  onChange={(value) => { setPlace(value); setHint(""); }}
                  describedBy={hint ? "home-place-hint" : undefined} />
              </div>
              <button
                type="submit"
                className="flex h-12 shrink-0 items-center justify-center gap-2 rounded-2xl bg-forest px-4 text-sm font-bold text-cream transition hover:bg-[#18553e] sm:px-6 sm:text-base dark:bg-forest-soft dark:hover:bg-[#24805c]"
              >
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={2}
                  className="h-4 w-4"
                  aria-hidden="true"
                >
                  <circle cx="11" cy="11" r="6.5" />
                  <path d="m16 16 4 4" strokeLinecap="round" />
                </svg>
                開始找房
              </button>
            </div>
            {hint && (
              <p
                id="home-place-hint"
                role="alert"
                className="mt-2 rounded-full bg-white/90 px-4 py-1.5 text-xs font-medium text-rose-700 dark:bg-home-night-card/90 dark:text-rose-300"
              >
                {hint}
              </p>
            )}
            <img
              src="/home/cat-peek.webp"
              alt=""
              aria-hidden="true"
              width={800}
              height={476}
              className="pointer-events-none absolute -right-2 top-0 hidden w-44 select-none lg:-top-[6.5rem] lg:block lg:w-48"
            />
          </form>
        </div>
      </section>

      {/* 桌面版卡片往上疊進主視覺（主視覺是 z-20，會蓋住卡片上緣；桌面卡片固定高、內容垂直置中，不受影響）。
          手機與平板卡片高度跟著內容走，疊上去會蓋掉第 1 步，所以改成接在主視覺下方。 */}
      <section className="relative z-10 mx-auto mt-4 max-w-[96rem] px-4 sm:px-6 md:-mt-6" aria-label="使用步驟">
        <div className="grid items-center gap-4 rounded-3xl bg-cream-card/95 p-4 shadow-[0_6px_18px_-16px_rgba(18,61,44,0.28)] backdrop-blur md:h-[170px] md:grid-cols-[1fr_auto_1fr_auto_1fr] md:gap-3 md:p-5 dark:bg-home-night-card/95">
          {STEPS.map((step, index) => (
            <div key={step.label} className="contents">
              {index > 0 && (
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={1.8}
                  className="mx-auto hidden h-5 w-5 text-forest/35 md:block dark:text-cream/35"
                  aria-hidden="true"
                >
                  <path d="M5 12h14m-5-5 5 5-5 5" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              )}
              {/* 桌面：每個步驟在自己的欄位置中。手機：三步上下排，整塊置中、圖示仍對齊。 */}
              <div className="mx-auto flex w-full max-w-[17rem] items-center gap-3.5 md:max-w-none md:justify-center">
                <div className="relative shrink-0">
                  <span className="absolute -left-1.5 -top-1.5 z-10 flex h-6 w-6 items-center justify-center rounded-full bg-gold text-xs font-bold text-forest">
                    {index + 1}
                  </span>
                  <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-cream text-forest dark:bg-white/5 dark:text-cream">
                    {step.icon}
                  </span>
                </div>
                <div>
                  <p className="font-display text-lg font-black text-forest dark:text-cream">
                    {step.label}
                  </p>
                  <p className="mt-1 text-sm leading-6 text-forest/60 dark:text-cream/60">
                    {step.description}
                  </p>
                </div>
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="mx-auto mt-5 max-w-[96rem] px-4 sm:px-6" aria-label="AI 租屋助手">
        <div className="flex items-center gap-4 rounded-3xl bg-cream-card p-5 md:hidden dark:bg-home-night-card">
          <img
            src="/home/cat-peek.webp"
            alt=""
            aria-hidden="true"
            className="h-20 w-24 shrink-0 object-contain"
          />
          <div>
            <p className="font-display text-lg font-black leading-snug text-forest dark:text-cream">
              不知道怎麼選？
              <br />
              問問 WOW 貓
            </p>
            <Link
              href="/assistant"
              className="mt-2 inline-flex rounded-full bg-forest px-4 py-2 text-xs font-bold text-cream transition hover:bg-[#18553e] dark:bg-forest-soft dark:hover:bg-[#24805c]"
            >
              開始和 WOW 貓聊天 →
            </Link>
          </div>
        </div>

        <div className="hidden items-center justify-between gap-4 overflow-hidden rounded-3xl bg-cream-card shadow-[0_6px_18px_-16px_rgba(18,61,44,0.28)] md:flex md:h-[170px] md:gap-6 md:pr-6 dark:bg-home-night-card">
          <img
            src="/home/help-banner.webp"
            alt=""
            width={1582}
            height={297}
            className="h-[170px] w-full min-w-0 flex-1 object-contain object-left dark:hidden"
          />
          <img
            src="/home/help-banner-dark.webp"
            alt=""
            width={1582}
            height={301}
            className="hidden h-[170px] w-full min-w-0 flex-1 object-contain object-left dark:block"
          />
          <Link
            href="/assistant"
            className="flex shrink-0 items-center gap-2 rounded-full bg-forest px-5 py-3 text-sm font-bold text-cream transition hover:bg-[#18553e] dark:bg-forest-soft dark:hover:bg-[#24805c]"
          >
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={1.8}
              className="h-5 w-5"
              aria-hidden="true"
            >
              <path
                d="M5 6.5A2.5 2.5 0 0 1 7.5 4h9A2.5 2.5 0 0 1 19 6.5v6a2.5 2.5 0 0 1-2.5 2.5H11l-4 4v-4h-.5A2.5 2.5 0 0 1 4 12.5v-6Z"
                strokeLinejoin="round"
              />
            </svg>
            開始和 WOW 貓聊天
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={2}
              className="h-4 w-4"
              aria-hidden="true"
            >
              <path d="m9 6 6 6-6 6" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </Link>
        </div>
      </section>

      {(
        <section className="mx-auto mt-9 max-w-[96rem] px-4 pb-12 sm:px-6" aria-labelledby="home-listings">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <h2
              id="home-listings"
              className="flex items-center gap-2 font-display text-2xl font-black tracking-tight text-forest dark:text-cream"
            >
              為你推薦的房源
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth={2.2}
                className="h-5 w-5 text-gold"
                aria-hidden="true"
              >
                <path d="M12 3v4M12 17v4M5 12H3m18 0h-2M7 7l-2-2m14 14-2-2" strokeLinecap="round" />
              </svg>
            </h2>
            <Link
              href="/search?renovation=standard"
              className="text-sm font-medium text-forest/65 transition hover:text-forest dark:text-cream/65 dark:hover:text-cream"
            >
              查看更多房源 →
            </Link>
          </div>
          {cards === null || cards.length > 0 ? <HomeListingRail cards={cards} /> : (
            <div className="mt-5 rounded-2xl bg-cream-card p-6 text-forest/70 dark:bg-home-night-card dark:text-cream/70" role="status">
              <p>{recommendationError ? "推薦房源暫時無法載入，請確認連線後再試一次。" : "目前沒有中階裝潢房源，稍後再來看看。"}</p>
              <button type="button" className="mt-3 rounded-full bg-forest px-5 py-2 text-sm font-bold text-cream hover:bg-forest-soft"
                onClick={() => setRecommendationRequest((current) => current + 1)}>重新載入推薦</button>
            </div>
          )}
        </section>
      )}
    </div>
  );
}

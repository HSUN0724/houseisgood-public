"use client";

import Link from "next/link";
import { useEffect, useState, type CSSProperties } from "react";

import {
  fetchPromos,
  linkHost,
  promoLabel,
  PROMO_INTERVAL_MS,
  type PromoSlide,
} from "@/lib/promos";

/** 圖片還沒載入（量不到比例）時先用直式 9:16。 */
const DEFAULT_RATIO = 9 / 16;
/** 手機上文字卡片的比例。 */
const TEXT_CARD_RATIO = 4 / 5;

function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

function SlideLink({ slide, children }: { slide: PromoSlide; children: React.ReactNode }) {
  if (!slide.link_url) return <>{children}</>;
  if (slide.link_url.startsWith("/")) {
    return (
      <Link href={slide.link_url} className="block h-full w-full">
        {children}
      </Link>
    );
  }
  return (
    <a
      href={slide.link_url}
      target="_blank"
      rel="noopener noreferrer sponsored"
      className="block h-full w-full"
    >
      {children}
    </a>
  );
}

/**
 * 輪播圖：整張顯示不裁切，比例和外框不同時（電腦版固定 9:16，放橫式圖就會
 * 這樣）用同一張圖的模糊放大版填滿空白。後台預覽也用這個元件。
 *
 * `onRatio` 回報圖片實際的寬高比，手機版的外框靠它跟著圖片變形。
 *
 * 圖片來自物件儲存，網址由後端給；不經 next/image 以免受 remotePatterns 限制。
 */
export function PromoImage({
  src,
  alt,
  loading = "lazy",
  onRatio,
}: {
  src: string;
  alt: string;
  loading?: "eager" | "lazy";
  onRatio?: (ratio: number) => void;
}) {
  return (
    <span className="relative block h-full w-full overflow-hidden">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={src}
        alt=""
        aria-hidden="true"
        loading={loading}
        className="absolute inset-0 h-full w-full scale-110 object-cover blur-xl brightness-75"
      />
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={src}
        alt={alt}
        loading={loading}
        onLoad={(event) => {
          const { naturalWidth, naturalHeight } = event.currentTarget;
          if (onRatio && naturalWidth > 0 && naturalHeight > 0) {
            onRatio(naturalWidth / naturalHeight);
          }
        }}
        className="relative h-full w-full object-contain"
      />
    </span>
  );
}

/** 沒有圖的輪播（只填網址且對方網站沒有分享圖）：標題、說明與網域。 */
function TextCard({ slide }: { slide: PromoSlide }) {
  const host = linkHost(slide.link_url);
  return (
    <div className="flex h-full w-full flex-col justify-between bg-gradient-to-br from-forest to-forest-soft p-5 text-cream">
      <div className="min-w-0">
        <p className="line-clamp-4 font-display text-xl font-black leading-snug">
          {promoLabel(slide)}
        </p>
        {slide.description && (
          <p className="mt-3 line-clamp-6 text-sm text-cream/80">{slide.description}</p>
        )}
      </div>
      {host && (
        <p className="truncate text-xs font-medium text-cream/70">
          {host} <span aria-hidden="true">→</span>
        </p>
      )}
    </div>
  );
}

/**
 * 搜尋頁篩選條件下方的推廣輪播，內容由後台「搜尋頁輪播」維護。
 *
 * 外框比例：手機版跟著目前這張圖的實際比例（直式圖就直、橫式圖就橫，最高
 * 佔畫面 65%）；電腦版在側欄裡固定 9:16，換圖時版面才不會上下跳。
 *
 * 每 5 秒換一張；滑鼠移上去或鍵盤聚焦時暫停，系統設定「減少動態效果」時
 * 不自動換。沒有可顯示的圖（或 API 失敗）時整塊不出現，不留空白。
 */
export function PromoCarousel() {
  const [slides, setSlides] = useState<PromoSlide[]>([]);
  const [index, setIndex] = useState(0);
  const [paused, setPaused] = useState(false);
  const [ratios, setRatios] = useState<Record<number, number>>({});

  useEffect(() => {
    let alive = true;
    fetchPromos()
      .then((rows) => {
        if (alive && Array.isArray(rows)) setSlides(rows);
      })
      .catch(() => {
        // 輪播只是附加內容，失敗就不顯示，不打擾找房。
      });
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    if (slides.length < 2 || paused || prefersReducedMotion()) return;
    const timer = window.setInterval(
      () => setIndex((current) => (current + 1) % slides.length),
      PROMO_INTERVAL_MS
    );
    return () => window.clearInterval(timer);
  }, [slides.length, paused]);

  if (slides.length === 0) return null;
  const active = Math.min(index, slides.length - 1);
  const current = slides[active];
  const ratio = current.image_url ? ratios[current.id] ?? DEFAULT_RATIO : TEXT_CARD_RATIO;

  return (
    <section
      aria-label="推薦活動"
      aria-roledescription="輪播"
      className="mt-6 border-t border-slate-100 pt-5 dark:border-white/10"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
    >
      {/* 手機：比例跟著圖片，寬度最多 100%、高度最多 65vh（寬 = 65vh × 比例）。電腦：固定 9:16。 */}
      <div
        data-testid="promo-frame"
        style={{ "--promo-ratio": String(ratio) } as CSSProperties}
        className="relative mx-auto aspect-[var(--promo-ratio)] w-[min(100%,calc(65vh*var(--promo-ratio)))] overflow-hidden rounded-2xl bg-slate-100 transition-[width] duration-500 dark:bg-white/5 xl:aspect-[9/16] xl:w-full"
      >
        {slides.map((slide, position) => (
          <div
            key={slide.id}
            role="group"
            aria-roledescription="投影片"
            aria-label={`${position + 1} / ${slides.length}：${promoLabel(slide)}`}
            aria-hidden={position !== active}
            className={`absolute inset-0 transition-opacity duration-700 ${
              position === active ? "opacity-100" : "pointer-events-none opacity-0"
            }`}
            // 隱藏中的投影片不該被 Tab 到。
            inert={position !== active}
          >
            <SlideLink slide={slide}>
              {slide.image_url ? (
                <PromoImage
                  src={slide.image_url}
                  alt={promoLabel(slide)}
                  loading={position === 0 ? "eager" : "lazy"}
                  onRatio={(value) =>
                    setRatios((known) =>
                      known[slide.id] === value ? known : { ...known, [slide.id]: value }
                    )
                  }
                />
              ) : (
                <TextCard slide={slide} />
              )}
            </SlideLink>
          </div>
        ))}
      </div>
      {slides.length > 1 && (
        <div className="mt-3 flex justify-center gap-2">
          {slides.map((slide, position) => (
            <button
              key={slide.id}
              type="button"
              aria-label={`顯示第 ${position + 1} 張：${promoLabel(slide)}`}
              aria-current={position === active ? "true" : undefined}
              onClick={() => setIndex(position)}
              className={`h-2 rounded-full transition-all ${
                position === active
                  ? "w-5 bg-forest dark:bg-cream"
                  : "w-2 bg-slate-300 hover:bg-slate-400 dark:bg-white/20"
              }`}
            />
          ))}
        </div>
      )}
    </section>
  );
}

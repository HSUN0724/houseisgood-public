"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ListingDetailDialog } from "@/components/ListingDetailDialog";
import { loadSearchHref } from "@/lib/search-url";
import { ListingCard } from "@/components/ListingCard";
import { LoginGate } from "@/components/LoginGate";
import { MemberPage } from "@/components/MemberPage";
import { api } from "@/lib/api";
import { useLoggedIn } from "@/lib/use-logged-in";
import type { Card, Meta } from "@/lib/types";

export default function FavoritesPage() {
  const [items, setItems] = useState<Card[]>([]);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [error, setError] = useState("");
  const loggedIn = useLoggedIn();
  const [detailId, setDetailId] = useState<number | null>(null);
  const [searchHref, setSearchHref] = useState("/search");
  useEffect(() => { setSearchHref(loadSearchHref()); }, []);

  useEffect(() => {
    if (!loggedIn) return;
    api<{ items: Card[] }>("/api/favorites")
      .then((data) => setItems(data.items))
      .catch((e) => setError(e.message));
    api<Meta>("/api/meta").then(setMeta).catch(() => undefined);
  }, [loggedIn]);

  return (
    <MemberPage title="我的收藏" description="把喜歡的房子，慢慢看成家的樣子。">
    {!loggedIn ? <LoginGate headingLevel={2} message="登入後即可收藏房屋，之後再回來慢慢挑。" /> : (
    <div className="favorites-content space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="section-title">收藏的好窩 <span className="ml-2 text-sm font-normal text-forest/60 dark:text-cream/60">{items.length} 間</span></h2>
        <Link href={searchHref} className="btn btn-ghost">繼續找房 →</Link>
      </div>

      {error && (
        <p role="alert" className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700 ring-1 ring-rose-200 dark:bg-rose-500/10 dark:text-rose-300 dark:ring-rose-500/30">
          {error}
        </p>
      )}

      {items.length === 0 && !error && (
        <div className="card p-10 text-center">
          <img src="/home/cat-peek.webp" alt="" width={800} height={476} className="mx-auto mb-5 h-24 w-40 object-contain" />
          <div className="mx-auto mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300">
            <svg
              viewBox="0 0 24 24"
              fill="none"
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
          </div>
          <p className="font-medium text-slate-800 dark:text-slate-200">還沒有收藏任何房屋</p>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">在搜尋結果點「收藏」，喜歡的房源就會出現在這裡。</p>
          <Link href={searchHref} className="btn btn-primary mt-4">
            去找房
          </Link>
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {items.map((card) => (
          <ListingCard
            key={card.id}
            card={card}
            furniture={meta?.furniture ?? {}}
            onOpenDetail={() => setDetailId(card.id)}
            favorited
            onFavoriteChange={(id, added) => {
              if (!added) setItems((current) => current.filter((item) => item.id !== id));
            }}
          />
        ))}
      </div>
    </div>
    )}
    <ListingDetailDialog id={detailId} onClose={() => setDetailId(null)} />
    </MemberPage>
  );
}

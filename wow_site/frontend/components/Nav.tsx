"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, useSyncExternalStore } from "react";
import {
  api,
  clearSessionCache,
  getCachedUser,
  loadSession,
  subscribeSession,
} from "@/lib/api";
import { loadSearchHref } from "@/lib/search-url";

const links = [
  { href: "/search", label: "搜尋" },
  { href: "/favorites", label: "收藏" },
  { href: "/compare", label: "比較" },
  { href: "/landlord", label: "房東專區" },
];

const landingLinks = [
  { href: "/search", label: "找房" },
  { href: "/favorites", label: "收藏" },
  { href: "/compare", label: "比較" },
  { href: "/landlord", label: "房東專區" },
];

export function Nav() {
  const user = useSyncExternalStore(subscribeSession, getCachedUser, () => null);
  const [dark, setDark] = useState(false);
  const [searchHref, setSearchHref] = useState("/search");
  const pathname = usePathname();
  const isLanding = pathname === "/";
  const isSearch = pathname === "/search";
  const isBranded = isLanding || isSearch || pathname.startsWith("/listing/") || ["/favorites", "/assistant", "/compare", "/landlord"].includes(pathname);

  useEffect(() => {
    void loadSession();
    setDark(document.documentElement.classList.contains("dark"));
  }, []);

  // Nav 在 root layout 不會重新掛載，換頁後重新讀取上次的搜尋網址。
  useEffect(() => {
    setSearchHref(loadSearchHref());
  }, [pathname]);

  function toggleTheme() {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle("dark", next);
    localStorage.setItem("theme", next ? "dark" : "light");
  }

  const isActive = (href: string) =>
    href === "/" ? pathname === "/" : pathname.startsWith(href);

  return (
    <header
      className={
        isBranded
          ? "site-nav-shell absolute inset-x-0 top-0 z-50 px-3 pt-2 sm:px-5"
          : "sticky top-0 z-40 border-b border-slate-200/80 bg-white/85 backdrop-blur dark:border-night-border dark:bg-night/85"
      }
    >
      <nav
        aria-label="主要導覽"
        className={
          isBranded
            ? "site-nav relative mx-auto flex max-w-[112rem] flex-wrap items-center gap-x-4 gap-y-2 rounded-2xl bg-cream-card/95 px-4 py-2.5 shadow-sm backdrop-blur sm:px-6 lg:px-8 dark:bg-forest"
            : "mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-4 sm:px-6 lg:px-8"
        }
      >
        <Link
          href={isLanding ? "/" : searchHref}
          className={`flex items-center gap-2.5 ${isBranded ? "site-nav-brand" : ""}`}
          aria-label="WOW 挖屋搜尋"
        >
          {isBranded ? (
            <img
              src="/favicon/android-chrome-192x192.png"
              alt=""
              width={64}
              height={64}
              className="h-10 w-10 rounded-full sm:h-11 sm:w-11"
            />
          ) : (
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-700 text-white shadow-sm dark:bg-emerald-600">
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth={1.8}
                className="h-5 w-5"
                aria-hidden="true"
              >
                <path d="M3 10.5 12 3l9 7.5" strokeLinecap="round" strokeLinejoin="round" />
                <path d="M5.5 9.5V20h13V9.5" strokeLinecap="round" strokeLinejoin="round" />
                <path d="M9.5 20v-5h5v5" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </span>
          )}
          <span className="leading-tight">
            <span
              className={
                isBranded
                  ? "block text-lg font-bold tracking-tight text-forest sm:text-2xl dark:text-cream"
                  : "block text-base font-bold tracking-tight text-slate-900 dark:text-white"
              }
            >
              WOW挖屋
            </span>
            {!isBranded && (
              <span className="hidden text-[10px] font-medium uppercase tracking-[0.18em] text-slate-400 sm:block dark:text-slate-400">
                Taipei rentals
              </span>
            )}
          </span>
        </Link>

        <div
          className={
            isBranded
              ? "site-nav-links order-3 flex w-full flex-wrap items-center justify-center gap-6"
              : "order-3 -mx-1 flex w-full flex-wrap items-center gap-1 sm:order-none sm:mx-0 sm:w-auto"
          }
        >
          {(isLanding ? landingLinks : links).map((link) => {
            const active = isActive(link.href);
            const highlighted = isLanding && link.href === "/search";
            const href = link.href === "/search" ? searchHref : link.href;
            return (
              <Link
                key={link.href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={
                  isBranded
                    ? `border-b-2 py-1 text-sm font-medium transition sm:text-base ${
                        active || highlighted
                          ? "border-gold text-forest dark:text-cream"
                          : "border-transparent text-forest/70 hover:text-forest dark:text-cream/75 dark:hover:text-cream"
                      }`
                    : `rounded-lg px-2.5 py-1.5 text-sm font-medium transition ${
                        active
                          ? "bg-emerald-50 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300"
                          : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-white/10 dark:hover:text-white"
                      }`
                }
              >
                {link.label}
              </Link>
            );
          })}
        </div>

        <div className={`ml-auto flex items-center gap-2 text-sm ${isBranded ? "site-nav-account min-w-0 max-w-full" : ""}`}>
          <button
            type="button"
            className={
              isBranded
                ? "inline-flex h-8 w-8 items-center justify-center rounded-full text-forest/70 transition hover:bg-forest/10 hover:text-forest sm:h-10 sm:w-10 dark:text-cream/80 dark:hover:bg-white/10 dark:hover:text-cream"
                : "btn btn-ghost h-8 w-8 px-0 py-0"
            }
            aria-label={dark ? "切換為淺色模式" : "切換為深色模式"}
            aria-pressed={dark}
            onClick={toggleTheme}
          >
            {dark ? (
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth={1.8}
                className="h-4 w-4 sm:h-5 sm:w-5"
                aria-hidden="true"
              >
                <circle cx="12" cy="12" r="4" />
                <path
                  d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"
                  strokeLinecap="round"
                />
              </svg>
            ) : (
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth={1.8}
                className="h-4 w-4 sm:h-5 sm:w-5"
                aria-hidden="true"
              >
                <path
                  d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            )}
          </button>
          {user ? (
            <>
              <span
                className={
                  isBranded
                    ? "max-w-[8rem] truncate text-xs text-forest/60 sm:max-w-[14rem] sm:text-sm dark:text-cream/70"
                    : "max-w-[8rem] truncate text-xs text-slate-500 sm:max-w-[12rem] dark:text-slate-400"
                }
              >
                {user.nickname || "會員"}
              </span>
              <button
                className={
                  isBranded
                    ? "rounded-full border border-forest/30 px-3 py-1.5 text-xs font-medium text-forest transition hover:bg-forest/5 sm:px-4 sm:py-2 sm:text-sm dark:border-cream/40 dark:text-cream dark:hover:bg-white/10"
                    : "btn btn-ghost px-3 py-1.5 text-xs"
                }
                onClick={async () => {
                  await api("/api/logout", { method: "POST" }).catch(() => undefined);
                  clearSessionCache();
                  window.location.href = "/";
                }}
              >
                登出
              </button>
            </>
          ) : (
            <>
              {pathname !== "/login" && (
                <Link
                  href="/login"
                  className={
                    isBranded
                      ? "rounded-full border border-forest/30 px-3 py-1.5 text-xs font-medium text-forest transition hover:bg-forest/5 sm:px-5 sm:py-2 sm:text-sm dark:border-cream/40 dark:text-cream dark:hover:bg-white/10"
                      : "btn btn-ghost px-3 py-1.5 text-xs"
                  }
                >
                  登入
                </Link>
              )}
              {pathname !== "/register" && (
                <Link
                  href="/register"
                  className={
                    isBranded
                      ? "rounded-full bg-forest px-3 py-1.5 text-xs font-medium text-cream transition hover:bg-[#18553e] sm:px-5 sm:py-2 sm:text-sm dark:bg-forest-soft dark:text-white dark:hover:bg-[#24805c]"
                      : "btn btn-primary px-3 py-1.5 text-xs"
                  }
                >
                  註冊
                </Link>
              )}
            </>
          )}
        </div>
      </nav>
    </header>
  );
}

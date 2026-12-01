"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { adminLogout } from "@/lib/admin-api";
import type { AdminUser } from "@/lib/admin-api";
import { roleLabel } from "@/lib/admin-permissions";
import { ADMIN_NAV, isActivePath, visibleNav } from "@/lib/admin-nav";

/**
 * 後台外框：頂列（帳號、登出）＋側欄。
 *
 * 側欄只依權限顯示**已完成**的項目；權限不足的入口乾脆不出現，
 * 真正的檢查仍然在 API（回 403）。
 */
export function AdminShell({
  admin,
  children,
}: {
  admin: AdminUser;
  children: React.ReactNode;
}) {
  const items = visibleNav(admin);
  const [loggingOut, setLoggingOut] = useState(false);

  // 側欄要在換頁時跟著變色。AdminShell 位於 layout，換頁不會重新掛載，
  // 所以必須以 usePathname() 當依賴（只讀一次 window.location 會永遠停在
  // 第一次進來的那一頁）。頁面是靜態預渲染且有 proxy，直接拿它的值 render
  // 會有 hydration mismatch，因此掛載後才寫進 state（Next 文件的做法）。
  const nextPathname = usePathname();
  const [pathname, setPathname] = useState("");

  useEffect(() => {
    setPathname(nextPathname ?? "");
  }, [nextPathname]);

  async function logout() {
    setLoggingOut(true);
    try {
      await adminLogout();
    } finally {
      // 不論後端回應如何都回登入頁，cookie 由後端清除。
      window.location.assign("/admin/login");
    }
  }

  return (
    <div className="flex min-h-dvh flex-col bg-slate-50 dark:bg-night">
      <header className="flex items-center justify-between gap-4 border-b border-slate-200 bg-white px-4 py-3 dark:border-night-border dark:bg-night-card sm:px-6">
        <div className="flex items-baseline gap-3">
          <Link
            href="/admin"
            className="text-base font-bold tracking-tight text-slate-900 dark:text-slate-100"
          >
            WOW 管理後台
          </Link>
          <span className="hidden text-xs text-slate-400 sm:inline">
            租屋網站營運與審核
          </span>
        </div>
        <div className="flex items-center gap-3 text-sm">
          <span className="text-slate-600 dark:text-slate-300">
            {admin.display_name}
          </span>
          <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600 dark:bg-white/10 dark:text-slate-300">
            {roleLabel(admin.role)}
          </span>
          <button
            type="button"
            className="btn btn-ghost"
            onClick={logout}
            disabled={loggingOut}
          >
            {loggingOut ? "登出中…" : "登出"}
          </button>
        </div>
      </header>

      <div className="mx-auto flex w-full max-w-7xl flex-1 gap-0 px-0 sm:gap-6 sm:px-6">
        <aside className="hidden w-48 shrink-0 py-6 sm:block">
          <nav aria-label="後台選單">
            <ul className="space-y-1">
              {items.map((item) => {
                const active = isActivePath(item.href, pathname);
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      aria-current={active ? "page" : undefined}
                      className={`block rounded-lg px-3 py-2 text-sm font-medium transition ${
                        active
                          ? "bg-emerald-50 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300"
                          : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/5"
                      }`}
                    >
                      {item.label}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </nav>
          <p className="mt-6 px-3 text-xs leading-relaxed text-slate-400">
            {ADMIN_NAV.length > items.length
              ? "其他功能建置中，完成後會出現在這裡。"
              : null}
          </p>
        </aside>

        <main className="min-w-0 flex-1 px-4 py-6 sm:px-0">{children}</main>
      </div>
    </div>
  );
}

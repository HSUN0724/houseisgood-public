"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { adminLogin, mustChangePassword } from "@/lib/admin-api";
import {
  ADMIN_CHANGE_PASSWORD_PATH,
  ADMIN_ROOT,
  safeNext,
} from "@/lib/admin-path";

export default function AdminLoginPage() {
  const router = useRouter();
  // 登入後要回到哪一頁。用 window.location 讀取，避免 useSearchParams
  // 讓整頁變成 Suspense fallback（登入頁就會先閃一下「載入中」）。
  const [next, setNext] = useState(ADMIN_ROOT);
  const [expired, setExpired] = useState(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setNext(safeNext(params.get("next")));
    setExpired(params.get("expired") === "1");
  }, []);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      // 後端成功後會設定 HttpOnly 的 wow_admin_session。
      const user = await adminLogin(email, password);
      router.replace(mustChangePassword(user) ? ADMIN_CHANGE_PASSWORD_PATH : next);
    } catch (e) {
      setError((e as Error).message);
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-dvh items-center justify-center bg-slate-50 px-4 dark:bg-night">
      <form onSubmit={submit} className="card w-full max-w-sm space-y-5 p-6 sm:p-8">
      <div className="space-y-1">
        <p className="text-xs font-semibold uppercase tracking-wider text-emerald-700 dark:text-emerald-400">
          WOW 挖屋
        </p>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
          管理後台登入
        </h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          僅限工作人員帳號，與租客帳號分開。
        </p>
      </div>

      {expired && (
        <p
          role="status"
          className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800 dark:bg-amber-500/10 dark:text-amber-300"
        >
          登入已失效，請重新登入。
        </p>
      )}

      <div className="space-y-4">
        <div>
          <label htmlFor="email" className="label">
            Email
          </label>
          <input
            id="email"
            className="input"
            type="email"
            autoComplete="username"
            placeholder="you@example.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
        </div>

        <div>
          <label htmlFor="password" className="label">
            密碼
          </label>
          <div className="relative">
            <input
              id="password"
              className="input pr-16"
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              placeholder="至少 12 碼"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
            <button
              type="button"
              className="absolute right-3 top-1/2 -translate-y-1/2 text-sm text-emerald-800 dark:text-emerald-400"
              aria-label={showPassword ? "隱藏密碼" : "顯示密碼"}
              aria-pressed={showPassword}
              onClick={() => setShowPassword((visible) => !visible)}
            >
              {showPassword ? "隱藏" : "顯示"}
            </button>
          </div>
        </div>
      </div>

      {error && (
        <p
          role="alert"
          className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-500/10 dark:text-rose-300"
        >
          {error}
        </p>
      )}

      <button className="btn btn-primary w-full py-2.5" disabled={submitting}>
        {submitting ? "登入中…" : "登入"}
      </button>

      <p className="text-center text-xs text-slate-400">
        <Link href="/" className="hover:underline">
          回到網站
        </Link>
      </p>
      </form>
    </div>
  );
}

"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { AuthScene, type AuthSceneHandle } from "@/components/AuthScene";

import { api, loadSession } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const sceneRef = useRef<AuthSceneHandle>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [remember, setRemember] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      // 後端成功後會設定 HttpOnly 的 wow_session cookie。
      await api("/api/login", {
        method: "POST",
        body: JSON.stringify({ email, password, remember_me: remember }),
      });
      // 會員資料在背景更新，開門影片結束後立即進入已預載的搜尋頁。
      void loadSession();
      router.prefetch?.("/search");
      await sceneRef.current?.playEntrance();
      router.push("/search");
    } catch (e) {
      setError((e as Error).message);
      // 驚嚇動畫只提供視覺回饋，不阻擋重試或取代 API 錯誤訊息。
      sceneRef.current?.playError();
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthScene mode="login" ref={sceneRef}>
      <form onSubmit={submit} className="card space-y-5 p-6 sm:p-8">
        <div className="space-y-1">
          <Link href="/" className="inline-flex items-center gap-1.5 text-sm font-semibold text-emerald-700 dark:text-emerald-400">
            <span aria-hidden="true">←</span> WOW 挖屋
          </Link>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">登入</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">登入後即可收藏、比較房屋，並使用 AI 租屋助手。</p>
        </div>

        <div className="space-y-4">
          <div>
            <label htmlFor="email" className="label">
              Email
            </label>
            <input
              id="email"
              className="input"
              type="email"
              autoComplete="email"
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
                placeholder="至少 8 碼"
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
              <button type="button" className="absolute right-3 top-1/2 -translate-y-1/2 text-sm text-emerald-800"
                aria-label={showPassword ? "隱藏密碼" : "顯示密碼"}
                aria-pressed={showPassword}
                onClick={() => setShowPassword((visible) => !visible)}>
                {showPassword ? "隱藏" : "顯示"}
              </button>
            </div>
          </div>
          <label className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
            <input
              type="checkbox"
              checked={remember}
              onChange={(e) => setRemember(e.target.checked)}
            />
            記住我（30 天）
          </label>
        </div>

        {error && (
          <p role="alert" className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-500/10 dark:text-rose-300">
            {error}
          </p>
        )}

        <button className="btn btn-primary w-full py-2.5" disabled={submitting}>
          {submitting ? "登入中…" : "登入"}
        </button>

        <p className="text-center text-sm text-slate-500 dark:text-slate-400">
          <Link href="/forgot-password" className="font-medium text-emerald-700 hover:underline dark:text-emerald-400">
            忘記密碼？
          </Link>
          {"　"}
          還沒有帳號？{" "}
          <Link href="/register" className="font-medium text-emerald-700 hover:underline dark:text-emerald-400">
            註冊
          </Link>
        </p>
      </form>
    </AuthScene>
  );
}

"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { AuthScene } from "@/components/AuthScene";

import { api } from "@/lib/api";

function ResetForm() {
  const params = useSearchParams();
  // 從信件連結自動取得憑證，不顯示或要求使用者手動輸入。
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    if (!token.trim()) {
      setError("重設連結無效，請重新申請重設密碼");
      return;
    }
    if (password !== confirm) {
      setError("兩次輸入的密碼不一致");
      return;
    }
    setBusy(true);
    try {
      const data = await api<{ message: string }>("/api/reset-password", {
        method: "POST",
        body: JSON.stringify({
          token,
          new_password: password,
          confirm_password: confirm,
        }),
      });
      setMessage(data.message);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="card space-y-5 p-6 sm:p-8">
      <div className="space-y-1">
        <Link
          href="/login"
          className="inline-flex items-center gap-1.5 text-sm font-semibold text-emerald-700 dark:text-emerald-400"
        >
          <span aria-hidden="true">←</span> 回登入
        </Link>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
          設定新密碼
        </h1>
        <p className="text-sm leading-6 text-slate-500 dark:text-slate-400">
          連結只可使用一次；完成後其他裝置會被登出。
        </p>
      </div>

      {!token.trim() && (
        <p role="alert" className="text-sm text-rose-700 dark:text-rose-300">
          重設連結無效，請重新申請重設密碼。
          <Link href="/forgot-password" className="ml-1 underline">
            重新申請
          </Link>
        </p>
      )}
      <div>
        <label htmlFor="password" className="label">
          新密碼
        </label>
        <input
          id="password"
          className="input"
          type="password"
          autoComplete="new-password"
          minLength={8}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
      </div>
      <div>
        <label htmlFor="confirm" className="label">
          確認新密碼
        </label>
        <input
          id="confirm"
          className="input"
          type="password"
          autoComplete="new-password"
          minLength={8}
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
          required
        />
      </div>

      {message && (
        <p className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800 dark:bg-emerald-500/10 dark:text-emerald-300">
          {message}
        </p>
      )}
      {error && (
        <p
          role="alert"
          className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-500/10 dark:text-rose-300"
        >
          {error}
        </p>
      )}

      <button className="btn btn-primary w-full py-2.5" disabled={busy || !token.trim()}>
        {busy ? "更新中…" : "更新密碼"}
      </button>
    </form>
  );
}

export default function ResetPasswordPage() {
  return (
    <AuthScene mode="reset-password">
      <Suspense
        fallback={<div className="card p-6 text-sm text-slate-500">載入中…</div>}
      >
        <ResetForm />
      </Suspense>
    </AuthScene>
  );
}

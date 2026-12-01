"use client";

import Link from "next/link";
import { useState } from "react";
import { AuthScene } from "@/components/AuthScene";

import { api } from "@/lib/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const data = await api<{ message: string }>("/api/forgot-password", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
      setMessage(data.message);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthScene mode="forgot-password">
      <form onSubmit={submit} className="card space-y-5 p-6 sm:p-8">
        <div className="space-y-1">
          <Link
            href="/login"
            className="inline-flex items-center gap-1.5 text-sm font-semibold text-emerald-700 dark:text-emerald-400"
          >
            <span aria-hidden="true">←</span> 回登入
          </Link>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
            忘記密碼
          </h1>
          <p className="text-sm leading-6 text-slate-500 dark:text-slate-400">
            輸入註冊時使用的 Email，我們會寄出重設連結（30 分鐘內有效）。
          </p>
        </div>

        <div>
          <label htmlFor="email" className="label">
            Email
          </label>
          <input
            id="email"
            className="input"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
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

        <button className="btn btn-primary w-full py-2.5" disabled={busy}>
          {busy ? "寄送中…" : "寄送重設連結"}
        </button>
      </form>
    </AuthScene>
  );
}

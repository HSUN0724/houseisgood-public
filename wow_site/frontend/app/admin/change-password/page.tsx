"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { changePassword, fetchAdmin, mustChangePassword } from "@/lib/admin-api";
import { ADMIN_LOGIN_PATH, ADMIN_ROOT } from "@/lib/admin-path";

/**
 * 強制改密碼頁。
 *
 * 刻意不套 `AdminGate`／`AdminShell`：那兩層會把「必須改密碼」的人導回這一頁，
 * 變成無限轉導。這一頁自己確認登入狀態。
 */
export default function AdminChangePasswordPage() {
  const router = useRouter();
  const [checking, setChecking] = useState(true);
  const [email, setEmail] = useState("");
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    let active = true;
    fetchAdmin()
      .then((admin) => {
        if (!active) return;
        if (!mustChangePassword(admin)) {
          // 不需要改密碼的人不必停在這一頁。
          router.replace(ADMIN_ROOT);
          return;
        }
        setEmail(admin.email);
        setChecking(false);
      })
      .catch(() => {
        if (active) window.location.assign(ADMIN_LOGIN_PATH);
      });
    return () => {
      active = false;
    };
  }, [router]);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError("");

    if (next !== confirm) {
      setError("兩次輸入的新密碼不一致");
      return;
    }
    if (next.length < 12) {
      setError("新密碼至少需要 12 個字元");
      return;
    }

    setSubmitting(true);
    try {
      await changePassword(current, next);
      router.replace(ADMIN_ROOT);
    } catch (e) {
      setError((e as Error).message);
      setSubmitting(false);
    }
  }

  if (checking) {
    return (
      <div className="flex min-h-dvh items-center justify-center bg-slate-50 px-4 dark:bg-night">
        <p className="text-sm text-slate-500 dark:text-slate-400" role="status">
          確認登入狀態…
        </p>
      </div>
    );
  }

  return (
    <div className="flex min-h-dvh items-center justify-center bg-slate-50 px-4 dark:bg-night">
      <form onSubmit={submit} className="card w-full max-w-sm space-y-5 p-6 sm:p-8">
        <div className="space-y-1">
          <p className="text-xs font-semibold uppercase tracking-wider text-emerald-700 dark:text-emerald-400">
            WOW 挖屋
          </p>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
            修改密碼
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            {email}：第一次登入、被重設或密碼已過期時，請先設定新密碼。
          </p>
        </div>

        <div className="space-y-4">
          <div>
            <label htmlFor="current" className="label">
              目前的密碼
            </label>
            <input
              id="current"
              className="input"
              type="password"
              autoComplete="current-password"
              value={current}
              onChange={(event) => setCurrent(event.target.value)}
              required
            />
            <p className="mt-1 text-xs text-slate-400">
              剛收到一次性密碼的話，就是那一組。
            </p>
          </div>

          <div>
            <label htmlFor="next" className="label">
              新密碼
            </label>
            <input
              id="next"
              className="input"
              type="password"
              autoComplete="new-password"
              value={next}
              onChange={(event) => setNext(event.target.value)}
              required
            />
          </div>

          <div>
            <label htmlFor="confirm" className="label">
              再輸入一次
            </label>
            <input
              id="confirm"
              className="input"
              type="password"
              autoComplete="new-password"
              value={confirm}
              onChange={(event) => setConfirm(event.target.value)}
              required
            />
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
          {submitting ? "儲存中…" : "設定新密碼"}
        </button>

        <p className="text-center text-xs text-slate-400">
          新密碼至少 12 碼、不可與目前相同。其他裝置會被登出。
        </p>
      </form>
    </div>
  );
}

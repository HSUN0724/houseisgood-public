"use client";

import Link from "next/link";
import { useState } from "react";
import { AuthScene } from "@/components/AuthScene";

import { api } from "@/lib/api";

type Step = "email" | "code" | "profile" | "done";

const STEP_LABEL: Record<Step, string> = {
  email: "1／3 電子郵件",
  code: "2／3 輸入驗證碼",
  profile: "3／3 設定帳號",
  done: "完成",
};

export default function RegisterPage() {
  const [step, setStep] = useState<Step>("email");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [nickname, setNickname] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [agree, setAgree] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [sendingCode, setSendingCode] = useState(false);

  async function sendCode(event?: React.FormEvent) {
    event?.preventDefault();
    if (busy) return;
    setError("");
    setBusy(true);
    setSendingCode(true);
    // 先顯示驗證碼輸入步驟，寄信在背景完成；完成前避免重複寄送或核碼。
    setStep("code");
    try {
      await api("/api/register/send-code", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
    } catch {
      // 寄送失敗仍停留在步驟 2，不顯示錯誤；使用者可重新寄送或更換 Email。
    } finally {
      setBusy(false);
      setSendingCode(false);
    }
  }

  async function verifyCode(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await api("/api/register/verify-code", {
        method: "POST",
        body: JSON.stringify({ email, code }),
      });
      setStep("profile");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function createAccount(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    if (password !== confirmPassword) {
      setError("兩次輸入的密碼不一致");
      return;
    }
    setBusy(true);
    try {
      await api("/api/register", {
        method: "POST",
        body: JSON.stringify({
          nickname,
          email,
          password,
          confirm_password: confirmPassword,
          agree_terms: agree,
        }),
      });
      setStep("done");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const errorBox = error ? (
    <p role="alert" className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-500/10 dark:text-rose-300">
      {error}
    </p>
  ) : null;

  if (step === "done") {
    return (
      <AuthScene mode="register">
        <div className="card space-y-4 p-6 text-center sm:p-8">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">註冊完成</h1>
          <p className="text-sm leading-6 text-slate-500 dark:text-slate-400">
            帳號已建立，請使用剛才設定的密碼登入。
          </p>
          <Link href="/login" className="btn btn-primary w-full py-2.5">
            前往登入
          </Link>
        </div>
      </AuthScene>
    );
  }

  return (
    <AuthScene mode="register">
      <form
        onSubmit={
          step === "email"
            ? sendCode
            : step === "code"
              ? verifyCode
              : createAccount
        }
        className="card space-y-5 p-6 sm:p-8"
      >
        <div className="space-y-1">
          <Link href="/" className="inline-flex items-center gap-1.5 text-sm font-semibold text-emerald-700 dark:text-emerald-400">
            <span aria-hidden="true">←</span> WOW 挖屋
          </Link>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">建立帳號</h1>
          <p className="text-sm leading-6 text-slate-500 dark:text-slate-400">
            {STEP_LABEL[step]}：完成 Email 驗證碼後即可建立帳號。
          </p>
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
              readOnly={step !== "email"}
              required
            />
          </div>

          {step === "code" && (
            <div>
              <label htmlFor="code" className="label">
                驗證碼（6 位數）
              </label>
              <input
                id="code"
                className="input"
                inputMode="numeric"
                autoComplete="one-time-code"
                pattern="[0-9]{6}"
                maxLength={6}
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
                required
              />
              <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                沒收到？
                <button type="button" disabled={busy} className="ml-1 font-medium text-emerald-700 hover:underline dark:text-emerald-400" onClick={() => sendCode()}>
                  重新寄送
                </button>
                ，或{" "}
                <button
                  type="button"
                  disabled={busy}
                  className="font-medium text-emerald-700 hover:underline dark:text-emerald-400"
                  onClick={() => {
                    setStep("email");
                    setCode("");
                    setError("");
                  }}
                >
                  換一個 Email
                </button>
              </p>
            </div>
          )}

          {step === "profile" && (
            <>
              <div>
                <label htmlFor="nickname" className="label">
                  暱稱
                </label>
                <input
                  id="nickname"
                  className="input"
                  maxLength={30}
                  value={nickname}
                  onChange={(e) => setNickname(e.target.value)}
                  required
                />
              </div>
              <div>
                <label htmlFor="password" className="label">
                  密碼
                </label>
                <input
                  id="password"
                  className="input"
                  type="password"
                  autoComplete="new-password"
                  placeholder="至少 8 碼，含英文字母與數字"
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
              </div>
              <div>
                <label htmlFor="confirm" className="label">
                  確認密碼
                </label>
                <input
                  id="confirm"
                  className="input"
                  type="password"
                  autoComplete="new-password"
                  minLength={8}
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  required
                />
              </div>
              <label className="flex items-start gap-2 text-sm text-slate-600 dark:text-slate-300">
                <input
                  type="checkbox"
                  className="mt-1"
                  checked={agree}
                  onChange={(e) => setAgree(e.target.checked)}
                  required
                />
                我已閱讀並同意服務條款與隱私權政策
              </label>
            </>
          )}
        </div>

        {errorBox}

        <button className="btn btn-primary w-full py-2.5" disabled={busy}>
          {busy && !sendingCode
            ? "處理中…"
            : step === "email"
              ? "寄送驗證碼"
              : step === "code"
                ? "驗證"
                : "建立帳號"}
        </button>

        <p className="text-center text-sm text-slate-500 dark:text-slate-400">
          已經有帳號？{" "}
          <Link href="/login" className="font-medium text-emerald-700 hover:underline dark:text-emerald-400">
            登入
          </Link>
        </p>
      </form>
    </AuthScene>
  );
}

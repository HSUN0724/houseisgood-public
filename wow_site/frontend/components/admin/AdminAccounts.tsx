"use client";

import { useCallback, useEffect, useState } from "react";

import {
  ACCOUNT_STATUS_LABEL,
  forcePasswordChange,
  createAdmin,
  fetchAdmins,
  lastLoginLabel,
  passwordHint,
  resetAdminPassword,
  ROLE_OPTIONS,
  updateAdmin,
  type AdminAccount,
} from "@/lib/admin-admins";

type OneTimePassword = { email: string; password: string };

/**
 * 管理員管理。
 *
 * 新增帳號與重設密碼都由後端產生一次性密碼，這裡只負責「顯示一次」——
 * 關掉之後就再也拿不到，只能再重設一次。
 */
export function AdminAccounts() {
  const [admins, setAdmins] = useState<AdminAccount[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [oneTime, setOneTime] = useState<OneTimePassword | null>(null);
  const [busyId, setBusyId] = useState<number | "new" | null>(null);

  const [showForm, setShowForm] = useState(false);
  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [role, setRole] = useState<AdminAccount["role"]>("operator");

  const load = useCallback(async () => {
    try {
      setAdmins(await fetchAdmins());
      setError("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function create(event: React.FormEvent) {
    event.preventDefault();
    setBusyId("new");
    setError("");
    setNotice("");
    try {
      const result = await createAdmin({
        email,
        display_name: displayName,
        role,
      });
      setOneTime({
        email: result.admin.email,
        password: result.initial_password,
      });
      setEmail("");
      setDisplayName("");
      setRole("operator");
      setShowForm(false);
      setNotice("已建立，請把一次性密碼交給對方");
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusyId(null);
    }
  }

  async function run(id: number, action: () => Promise<unknown>, message: string) {
    setBusyId(id);
    setError("");
    setNotice("");
    try {
      await action();
      setNotice(message);
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusyId(null);
    }
  }

  async function resetPassword(admin: AdminAccount) {
    await run(
      admin.id,
      async () => {
        const result = await resetAdminPassword(admin.id);
        setOneTime({
          email: result.admin.email,
          password: result.initial_password,
        });
      },
      "已重設密碼，該帳號所有裝置都被登出"
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
            管理員
          </h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            帳號與租客完全分開；密碼由系統產生，第一次登入必須修改。
          </p>
        </div>
        <button
          type="button"
          className="btn btn-primary"
          onClick={() => setShowForm((open) => !open)}
        >
          {showForm ? "取消新增" : "新增管理員"}
        </button>
      </div>

      {oneTime && (
        <div className="space-y-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:bg-amber-500/10 dark:text-amber-200">
          <p>
            <span className="font-semibold">{oneTime.email}</span> 的一次性密碼：
          </p>
          <p className="font-mono text-base tracking-wider">{oneTime.password}</p>
          <p className="text-xs">
            只顯示這一次。對方登入後會被要求改成自己的密碼。
          </p>
          <button
            type="button"
            className="btn btn-ghost py-1"
            onClick={() => setOneTime(null)}
          >
            我已複製
          </button>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="flex flex-wrap items-center gap-3 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-500/10 dark:text-rose-300"
        >
          <span>{error}</span>
          <button type="button" className="btn btn-ghost" onClick={() => void load()}>
            重試
          </button>
        </div>
      )}

      {notice && (
        <p role="status" className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800 dark:bg-emerald-500/10 dark:text-emerald-300">
          {notice}
        </p>
      )}

      {showForm && (
        <form onSubmit={create} className="card space-y-3 p-4">
          <div className="grid gap-2 sm:grid-cols-3">
            <label className="text-xs text-slate-600 dark:text-slate-300">
              Email
              <input
                className="input mt-1"
                type="email"
                value={email}
                aria-label="Email"
                onChange={(event) => setEmail(event.target.value)}
                required
              />
            </label>
            <label className="text-xs text-slate-600 dark:text-slate-300">
              名稱
              <input
                className="input mt-1"
                value={displayName}
                aria-label="名稱"
                onChange={(event) => setDisplayName(event.target.value)}
                required
              />
            </label>
            <label className="text-xs text-slate-600 dark:text-slate-300">
              角色
              <select
                className="input mt-1"
                value={role}
                aria-label="角色"
                onChange={(event) =>
                  setRole(event.target.value as AdminAccount["role"])
                }
              >
                {ROLE_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <button className="btn btn-primary py-1" disabled={busyId === "new"}>
            {busyId === "new" ? "建立中…" : "建立並產生密碼"}
          </button>
        </form>
      )}

      {loading ? (
        <p className="text-sm text-slate-500 dark:text-slate-400" role="status">
          載入管理員…
        </p>
      ) : (
        <div className="card overflow-x-auto p-0">
          <table className="w-full min-w-[46rem] text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-left text-xs text-slate-500 dark:border-night-border dark:text-slate-400">
                <th scope="col" className="p-3 font-medium">
                  Email
                </th>
                <th scope="col" className="p-3 font-medium">
                  名稱
                </th>
                <th scope="col" className="p-3 font-medium">
                  角色
                </th>
                <th scope="col" className="p-3 font-medium">
                  狀態
                </th>
                <th scope="col" className="p-3 font-medium">
                  最後登入
                </th>
                <th scope="col" className="p-3 text-right font-medium">
                  操作
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-night-border">
              {admins.map((admin) => {
                const hint = passwordHint(admin);
                const busy = busyId === admin.id;
                return (
                  <tr key={admin.id} className="align-top">
                    <td className="p-3 text-slate-700 dark:text-slate-200">
                      {admin.email}
                    </td>
                    <td className="p-3 text-slate-700 dark:text-slate-200">
                      {admin.display_name}
                    </td>
                    <td className="p-3">
                      <select
                        className="input py-1"
                        aria-label={`${admin.email} 的角色`}
                        value={admin.role}
                        disabled={busy}
                        onChange={(event) =>
                          void run(
                            admin.id,
                            () =>
                              updateAdmin(admin.id, {
                                role: event.target.value as AdminAccount["role"],
                              }),
                            "已更新角色，該帳號的登入已被登出"
                          )
                        }
                      >
                        {ROLE_OPTIONS.map((option) => (
                          <option key={option.value} value={option.value}>
                            {option.label}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="p-3">
                      <span
                        className={`rounded-full px-2 py-0.5 text-xs ${
                          admin.status === "A"
                            ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300"
                            : "bg-slate-100 text-slate-600 dark:bg-white/10 dark:text-slate-300"
                        }`}
                      >
                        {ACCOUNT_STATUS_LABEL[admin.status]}
                      </span>
                      {hint && (
                        <span className="ml-1 text-xs text-amber-700 dark:text-amber-400">
                          {hint}
                        </span>
                      )}
                    </td>
                    <td className="p-3 text-xs tabular-nums text-slate-500 dark:text-slate-400">
                      {lastLoginLabel(admin.last_login_at)}
                    </td>
                    <td className="p-3 text-right whitespace-nowrap">
                      <button
                        type="button"
                        className="btn btn-ghost py-1"
                        disabled={busy}
                        onClick={() =>
                          void run(
                            admin.id,
                            () =>
                              updateAdmin(admin.id, {
                                enabled: admin.status !== "A",
                              }),
                            admin.status === "A" ? "已停用" : "已啟用"
                          )
                        }
                      >
                        {admin.status === "A" ? "停用" : "啟用"}
                      </button>
                      <button
                        type="button"
                        className="btn btn-ghost ml-1 py-1"
                        disabled={busy}
                        onClick={() => void resetPassword(admin)}
                      >
                        重設密碼
                      </button>
                      <button
                        type="button"
                        className="btn btn-ghost ml-1 py-1"
                        disabled={busy}
                        onClick={() =>
                          void run(
                            admin.id,
                            () => forcePasswordChange(admin.id),
                            "已要求對方下次登入先改密碼"
                          )
                        }
                      >
                        強制變更
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

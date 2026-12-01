"use client";

import { useCallback, useEffect, useState } from "react";

import { fetchAdmins, type AdminAccount } from "@/lib/admin-admins";
import {
  actionLabel,
  AUDIT_ACTION_LABEL,
  detailText,
  fetchAudit,
  formatAuditTime,
  type AuditEntry,
  type AuditPage,
} from "@/lib/admin-audit";

/**
 * 稽核紀錄（只讀）。
 *
 * 預設不顯示 `admin.login.success`——它每次登入都寫一筆，不濾的話最近紀錄
 * 幾乎都是它。
 */
export function AuditLog() {
  const [page, setPage] = useState<AuditPage | null>(null);
  const [admins, setAdmins] = useState<AdminAccount[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [action, setAction] = useState("");
  const [adminId, setAdminId] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [includeLogin, setIncludeLogin] = useState(false);
  const [pageNumber, setPageNumber] = useState(1);
  const [expanded, setExpanded] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setPage(
        await fetchAudit({
          action: action || undefined,
          admin_id: adminId ? Number(adminId) : undefined,
          // 日期只給到日，補上時間邊界，避免只查到當天 00:00。
          created_from: from ? `${from}T00:00:00` : undefined,
          created_to: to ? `${to}T23:59:59` : undefined,
          include_login_success: includeLogin,
          page: pageNumber,
        })
      );
      setError("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, [action, adminId, from, to, includeLogin, pageNumber]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    fetchAdmins()
      .then(setAdmins)
      .catch(() => {
        // 篩選用的下拉選單拿不到就算了，不影響瀏覽紀錄。
      });
  }, []);

  function applyFilter(event: React.FormEvent) {
    event.preventDefault();
    setExpanded(null);
    setPageNumber(1);
    void load();
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
          稽核紀錄
        </h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          誰在什麼時候做了什麼；只保留、不提供刪除。
        </p>
      </div>

      <form onSubmit={applyFilter} className="card flex flex-wrap items-end gap-2 p-3">
        <label className="text-xs text-slate-600 dark:text-slate-300">
          動作
          <select
            className="input mt-1"
            value={action}
            aria-label="動作"
            onChange={(event) => setAction(event.target.value)}
          >
            <option value="">全部</option>
            {Object.entries(AUDIT_ACTION_LABEL).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </label>

        <label className="text-xs text-slate-600 dark:text-slate-300">
          管理員
          <select
            className="input mt-1"
            value={adminId}
            aria-label="管理員"
            onChange={(event) => setAdminId(event.target.value)}
          >
            <option value="">全部</option>
            {admins.map((admin) => (
              <option key={admin.id} value={admin.id}>
                {admin.display_name}（{admin.email}）
              </option>
            ))}
          </select>
        </label>

        <label className="text-xs text-slate-600 dark:text-slate-300">
          起
          <input
            type="date"
            className="input mt-1"
            value={from}
            aria-label="起日"
            onChange={(event) => setFrom(event.target.value)}
          />
        </label>

        <label className="text-xs text-slate-600 dark:text-slate-300">
          迄
          <input
            type="date"
            className="input mt-1"
            value={to}
            aria-label="迄日"
            onChange={(event) => setTo(event.target.value)}
          />
        </label>

        <label className="flex items-center gap-1.5 text-xs text-slate-600 dark:text-slate-300">
          <input
            type="checkbox"
            checked={includeLogin}
            onChange={(event) => setIncludeLogin(event.target.checked)}
          />
          包含登入成功
        </label>

        <button className="btn btn-primary py-1">套用</button>
      </form>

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

      {loading && !page ? (
        <p className="text-sm text-slate-500 dark:text-slate-400" role="status">
          載入紀錄…
        </p>
      ) : page ? (
        <section className="card overflow-x-auto p-0">
          <table className="w-full min-w-[48rem] text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-left text-xs text-slate-500 dark:border-night-border dark:text-slate-400">
                <th scope="col" className="p-3 font-medium">
                  時間
                </th>
                <th scope="col" className="p-3 font-medium">
                  管理員
                </th>
                <th scope="col" className="p-3 font-medium">
                  動作
                </th>
                <th scope="col" className="p-3 font-medium">
                  對象
                </th>
                <th scope="col" className="p-3 font-medium">
                  IP
                </th>
                <th scope="col" className="p-3" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-night-border">
              {page.entries.map((entry) => (
                <AuditRow
                  key={entry.id}
                  entry={entry}
                  expanded={expanded === entry.id}
                  onToggle={() =>
                    setExpanded((current) =>
                      current === entry.id ? null : entry.id
                    )
                  }
                />
              ))}
              {page.entries.length === 0 && (
                <tr>
                  <td colSpan={6} className="p-4 text-center text-slate-400">
                    沒有符合條件的紀錄
                  </td>
                </tr>
              )}
            </tbody>
          </table>

          <div className="flex items-center justify-between border-t border-slate-100 px-3 py-2 text-xs text-slate-500 dark:border-night-border dark:text-slate-400">
            <span>
              共 {page.total} 筆・第 {page.page} / {page.pages} 頁
            </span>
            <span className="flex gap-2">
              <button
                type="button"
                className="btn btn-ghost py-1"
                disabled={page.page <= 1}
                onClick={() => setPageNumber((value) => Math.max(1, value - 1))}
              >
                上一頁
              </button>
              <button
                type="button"
                className="btn btn-ghost py-1"
                disabled={page.page >= page.pages}
                onClick={() => setPageNumber((value) => value + 1)}
              >
                下一頁
              </button>
            </span>
          </div>
        </section>
      ) : null}
    </div>
  );
}

function AuditRow({
  entry,
  expanded,
  onToggle,
}: {
  entry: AuditEntry;
  expanded: boolean;
  onToggle: () => void;
}) {
  return [
    <tr key={entry.id}>
      <td className="p-3 tabular-nums text-slate-500 dark:text-slate-400">
        {formatAuditTime(entry.created_at)}
      </td>
      <td className="p-3 text-slate-700 dark:text-slate-200">
        {entry.admin_email ?? <span className="text-slate-400">系統／CLI</span>}
      </td>
      <td className="p-3 text-slate-700 dark:text-slate-200">
        {actionLabel(entry.action)}
        <span className="ml-1 font-mono text-[11px] text-slate-400">
          {entry.action}
        </span>
      </td>
      <td className="p-3 text-xs text-slate-500 dark:text-slate-400">
        {entry.target_type ? `${entry.target_type} ${entry.target_id ?? ""}` : "—"}
      </td>
      <td className="p-3 font-mono text-xs text-slate-500">{entry.ip ?? "—"}</td>
      <td className="p-3 text-right">
        <button
          type="button"
          className="btn btn-ghost py-1"
          onClick={onToggle}
          aria-expanded={expanded}
        >
          {expanded ? "收起" : "詳細"}
        </button>
      </td>
    </tr>,
    expanded ? (
      <tr key={`${entry.id}-detail`}>
        <td colSpan={6} className="pb-3">
          <pre className="max-h-64 overflow-auto rounded-lg bg-slate-900 p-3 text-xs leading-relaxed text-slate-100">
            {detailText(entry.detail)}
          </pre>
        </td>
      </tr>
    ) : null,
  ];
}

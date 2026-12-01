"use client";

import { useEffect, useState } from "react";

import type { JobDefinition } from "@/lib/admin-jobs";

/**
 * 任務的失敗通知收件人。
 *
 * 每個任務各自一份清單；寄信由 worker 負責（同一個任務有冷卻，避免洗版）。
 * SMTP 沒設定時畫面要講清楚，否則使用者會以為加了信箱就會收到信。
 */
export function JobNotifications({
  job,
  busy,
  smtpConfigured,
  cooldownMinutes,
  onAdd,
  onToggle,
  onRemove,
  onTest,
  onSaveSettings,
}: {
  job: JobDefinition;
  busy: boolean;
  smtpConfigured: boolean;
  cooldownMinutes: number;
  onAdd: (email: string) => void;
  onToggle: (email: string, enabled: boolean) => void;
  onRemove: (email: string) => void;
  onTest: (email: string) => void;
  onSaveSettings: (minutes: number | null) => void;
}) {
  const [email, setEmail] = useState("");
  // 這個任務實際生效的冷卻分鐘數（沒有覆寫就跟隨全域）。
  const effective =
    job.alert_cooldown_minutes === null
      ? cooldownMinutes
      : job.alert_cooldown_minutes;

  const [cooldown, setCooldown] = useState(
    job.alert_cooldown_minutes === null ? "" : String(job.alert_cooldown_minutes)
  );

  // 存檔後外層會重新載入，這裡跟著同步（例如「跟隨全域」被設成具體數字）。
  useEffect(() => {
    setCooldown(
      job.alert_cooldown_minutes === null ? "" : String(job.alert_cooldown_minutes)
    );
  }, [job.alert_cooldown_minutes]);

  function submit(event: React.FormEvent) {
    event.preventDefault();
    const value = email.trim();
    if (!value) return;
    onAdd(value);
    setEmail("");
  }

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="text-xs font-medium text-slate-700 dark:text-slate-200">
          失敗通知
        </h4>
        {!smtpConfigured && (
          <span
            role="status"
            className="rounded bg-amber-50 px-2 py-0.5 text-xs text-amber-800 dark:bg-amber-500/10 dark:text-amber-300"
          >
            SMTP 未設定，通知不會寄出
          </span>
        )}
      </div>

      {job.notifications.length === 0 ? (
        <p className="mt-1 text-xs text-slate-400">
          目前沒有收件人，這個任務失敗不會通知任何人。
        </p>
      ) : (
        <ul className="mt-1 space-y-1">
          {job.notifications.map((item) => (
            <li
              key={item.email}
              className="flex flex-wrap items-center gap-2 text-xs"
            >
              <span className="text-slate-700 dark:text-slate-200">
                {item.email}
              </span>
              <span
                className={
                  item.enabled
                    ? "text-emerald-700 dark:text-emerald-400"
                    : "text-slate-400"
                }
              >
                {item.enabled ? "啟用中" : "已停用"}
              </span>
              <button
                type="button"
                className="btn btn-ghost py-0.5"
                disabled={busy}
                onClick={() => onToggle(item.email, !item.enabled)}
              >
                {item.enabled ? "停用" : "啟用"}
              </button>
              <button
                type="button"
                className="btn btn-ghost py-0.5"
                disabled={busy || !smtpConfigured}
                title={smtpConfigured ? undefined : "SMTP 未設定"}
                onClick={() => onTest(item.email)}
              >
                測試
              </button>
              <button
                type="button"
                className="btn btn-ghost py-0.5 text-rose-600 dark:text-rose-400"
                disabled={busy}
                onClick={() => onRemove(item.email)}
              >
                移除
              </button>
            </li>
          ))}
        </ul>
      )}

      <form onSubmit={submit} className="mt-2 flex flex-wrap items-center gap-2">
        <label htmlFor={`notify-${job.key}`} className="sr-only">
          {job.label} 的通知信箱
        </label>
        <input
          id={`notify-${job.key}`}
          className="input w-56 py-1"
          type="email"
          placeholder="you@example.com"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
        />
        <button type="submit" className="btn btn-ghost py-1" disabled={busy}>
          新增
        </button>
      </form>

      <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3 text-xs dark:border-night-border">
        <label htmlFor={`cooldown-${job.key}`} className="text-slate-600 dark:text-slate-300">
          冷卻
        </label>
        <input
          id={`cooldown-${job.key}`}
          className="input w-16 py-1"
          type="number"
          min={0}
          max={1440}
          placeholder={String(cooldownMinutes)}
          value={cooldown}
          onChange={(event) => setCooldown(event.target.value)}
        />
        <span className="text-slate-500 dark:text-slate-400">
          分鐘（空白 = 跟隨全域 {cooldownMinutes} 分鐘）
        </span>
        <button
          type="button"
          className="btn btn-ghost py-1"
          disabled={busy}
          onClick={() =>
            onSaveSettings(cooldown.trim() === "" ? null : Number(cooldown))
          }
        >
          儲存冷卻
        </button>
      </div>

      <p className="mt-1 text-xs text-slate-400">
        {effective > 0
          ? `任務失敗時寄信；同一個任務 ${effective} 分鐘內最多一封。`
          : "任務失敗時每次都會寄信。"}
        內容包含 log 尾端 20 行。按「測試」會立刻寄一封測試信，不受冷卻影響。
      </p>
    </div>
  );
}

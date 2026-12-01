"use client";

import { useState } from "react";

import { JobNotifications } from "@/components/admin/JobNotifications";
import { JobTriggerEditor } from "@/components/admin/JobTriggerEditor";
import { ScheduleEditor, type SchedulePayload } from "@/components/admin/ScheduleEditor";
import {
  formatClock,
  formatDuration,
  isActiveStatus,
  JOB_STATUS_TONE,
  scheduleSummary,
  type JobDefinition,
  type JobEdge,
} from "@/lib/admin-jobs";

const CONDITION_LABELS: Record<JobEdge["condition"], string> = {
  success: "成功後",
  failure: "失敗後",
  always: "不論結果",
};

/**
 * 任務清單（表格）。
 *
 * 每個任務一列，「排程」按鈕會在下一列展開編輯器；一次只展開一個。
 * 只有該 runner 有 worker 在線時才能按「執行」——否則按了也只是排隊，
 * 使用者會以為任務已經開始跑（後端也會回 409）。
 */
export function JobTable({
  jobs,
  canRun,
  canManage,
  onlineRunners,
  busyKey,
  expandedKey,
  onRun,
  onCancel,
  onToggleEditor,
  onSaveSchedule,
  onSaveTrigger,
  onEdit,
  onDelete,
  smtpConfigured,
  cooldownMinutes,
  onAddNotification,
  onToggleNotification,
  onRemoveNotification,
  onTestNotification,
  onSaveNotificationSettings,
}: {
  jobs: JobDefinition[];
  canRun: boolean;
  canManage: boolean;
  onlineRunners: Set<string>;
  busyKey: number | null;
  expandedKey: number | null;
  onRun: (key: number) => void;
  onCancel: (jobId: number) => void;
  onToggleEditor: (key: number) => void;
  onSaveSchedule: (key: number, payload: SchedulePayload) => void;
  onSaveTrigger: (key: number, trigger: JobEdge | null) => void;
  onEdit: (key: number) => void;
  onDelete: (key: number) => void;
  smtpConfigured: boolean;
  cooldownMinutes: number;
  onAddNotification: (key: number, email: string) => void;
  onToggleNotification: (key: number, email: string, enabled: boolean) => void;
  onRemoveNotification: (key: number, email: string) => void;
  onTestNotification: (key: number, email: string) => void;
  onSaveNotificationSettings: (key: number, minutes: number | null) => void;
}) {
  // 刪除是不可逆的，用兩段式確認（同一時間只確認一個）。
  const [confirming, setConfirming] = useState<number | null>(null);
  // 展開後有兩個頁籤：排程（什麼時候跑）與通知（失敗時通知誰）。
  const [openTab, setOpenTab] = useState<"schedule" | "notify">("schedule");

  if (jobs.length === 0) {
    return (
      <p className="text-sm text-slate-500 dark:text-slate-400">
        目前沒有可執行的任務。
      </p>
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[44rem] text-sm">
        <thead>
          <tr className="border-b border-slate-200 text-left text-xs text-slate-500 dark:border-night-border dark:text-slate-400">
            <th scope="col" className="py-2 pr-3 font-medium">
              任務
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              上次執行
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              排程
            </th>
            <th scope="col" className="py-2 text-right font-medium">
              操作
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 dark:divide-night-border">
          {jobs.map((job) => {
            const last = job.last_job;
            const tone = last ? JOB_STATUS_TONE[last.status] : null;
            const active = last ? isActiveStatus(last.status) : false;
            const busy = busyKey === job.key;
            const open = expandedKey === job.key;
            const workerReady = onlineRunners.has(job.runner);
            const runnable = canRun && job.enabled && workerReady && !job.params_error;

            return [
              <tr key={job.key} className="align-top">
                <td className="py-3 pr-3">
                  <p className="font-medium text-slate-900 dark:text-slate-100">
                    {job.label}
                    {!job.enabled && (
                      <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-500 dark:bg-white/10 dark:text-slate-400">
                        已停用
                      </span>
                    )}
                  </p>
                  <p className="font-mono text-[11px] text-slate-400">#{job.key}</p>
                  <p className="mt-0.5 hidden max-w-md text-xs text-slate-500 sm:block dark:text-slate-400">
                    {job.description}
                  </p>
                  {!!Object.keys(job.params ?? {}).length && (
                    <p className="mt-1 flex flex-wrap gap-1">
                      {Object.entries(job.params).map(([name, value]) => (
                        <span
                          key={name}
                          className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-600 dark:bg-white/10 dark:text-slate-300"
                        >
                          {name}={String(value)}
                        </span>
                      ))}
                    </p>
                  )}
                  {job.trigger && (
                    <p className="mt-1 text-[11px] text-emerald-700 dark:text-emerald-400">
                      前置：#{job.trigger.key}（{CONDITION_LABELS[job.trigger.condition]}）
                    </p>
                  )}
                  {job.params_error && (
                    <p className="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
                      參數與程式表頭不一致，請重新儲存
                    </p>
                  )}
                  {job.runner !== "server" && (
                    <p className="mt-0.5 text-xs text-amber-700 dark:text-amber-400">
                      需 {job.runner} worker
                    </p>
                  )}
                </td>

                <td className="py-3 pr-3">
                  {last && tone ? (
                    <>
                      <span
                        className={`rounded-full px-2 py-0.5 text-xs font-medium ${tone.badge}`}
                      >
                        {tone.label}
                      </span>
                      <p className="mt-1 text-xs tabular-nums text-slate-500 dark:text-slate-400">
                        {formatDuration(last.duration_seconds)} ·{" "}
                        {formatClock(last.requested_at)}
                      </p>
                      {last.message && (
                        <p className="text-xs text-rose-600 dark:text-rose-400">
                          {last.message}
                        </p>
                      )}
                      {last.alert_sent_at && (
                        <p className="text-xs text-emerald-700 dark:text-emerald-400">
                          已通知 {formatClock(last.alert_sent_at)}
                        </p>
                      )}
                      {last.alert_error && (
                        <p
                          className="text-xs text-rose-600 dark:text-rose-400"
                          title={last.alert_error}
                        >
                          通知寄送失敗
                        </p>
                      )}
                    </>
                  ) : (
                    <span className="text-xs text-slate-400">從未執行</span>
                  )}
                </td>

                <td className="py-3 pr-3">
                  <p className="text-xs text-slate-700 dark:text-slate-200">
                    {scheduleSummary(job.schedule)}
                  </p>
                  {job.schedule.enabled && job.schedule.next_run_at && (
                    <p className="text-xs tabular-nums text-slate-400">
                      下次 {formatClock(job.schedule.next_run_at)}
                    </p>
                  )}
                </td>

                <td className="py-3 text-right whitespace-nowrap">
                  {canRun ? (
                    <>
                      {active && last ? (
                        <button
                          type="button"
                          className="btn btn-ghost py-1"
                          onClick={() => onCancel(last.id)}
                          disabled={busy || last.cancel_requested}
                        >
                          {last.cancel_requested ? "取消中…" : "取消"}
                        </button>
                      ) : (
                        <button
                          type="button"
                          className="btn btn-primary py-1"
                          onClick={() => onRun(job.key)}
                          disabled={busy || !runnable}
                          title={
                            !job.enabled
                              ? "任務已停用"
                              : !workerReady
                                ? `需要 ${job.runner} worker 在線`
                                : undefined
                          }
                        >
                          {busy ? "送出中…" : "執行"}
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn btn-ghost ml-1 py-1"
                        onClick={() => {
                          if (open && openTab === "schedule") {
                            onToggleEditor(job.key);
                            return;
                          }
                          setOpenTab("schedule");
                          if (!open) onToggleEditor(job.key);
                        }}
                        aria-expanded={open}
                      >
                        排程
                      </button>
                      <button
                        type="button"
                        className="btn btn-ghost ml-1 py-1"
                        onClick={() => {
                          if (open && openTab === "notify") {
                            onToggleEditor(job.key);
                            return;
                          }
                          setOpenTab("notify");
                          if (!open) onToggleEditor(job.key);
                        }}
                        aria-expanded={open}
                      >
                        通知
                      </button>
                      {canManage && (
                        <>
                          <button
                            type="button"
                            className="btn btn-ghost ml-1 py-1"
                            onClick={() => onEdit(job.key)}
                          >
                            編輯
                          </button>
                          <button
                            type="button"
                            className="btn btn-ghost ml-1 py-1 text-rose-600 dark:text-rose-400"
                            onClick={() => setConfirming(job.key)}
                            disabled={active}
                            title={active ? "任務執行中，請先取消" : undefined}
                          >
                            刪除
                          </button>
                        </>
                      )}
                    </>
                  ) : (
                    <span className="text-xs text-slate-400">唯讀</span>
                  )}
                  {canRun && !job.enabled && (
                    <p className="mt-1 text-[11px] text-slate-400">任務已停用</p>
                  )}
                  {canRun && job.enabled && !workerReady && (
                    <p className="mt-1 text-[11px] text-rose-600 dark:text-rose-400">
                      需要 {job.runner} worker 在線
                    </p>
                  )}
                </td>
              </tr>,
              confirming === job.key ? (
                <tr key={`${job.key}-confirm`}>
                  <td colSpan={4} className="pb-3">
                    <div className="flex flex-wrap items-center gap-3 rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-800 dark:bg-rose-500/10 dark:text-rose-300">
                      <span>
                        確定刪除「{job.label}」？歷史執行紀錄會保留，但排程會一併刪除。
                      </span>
                      <button
                        type="button"
                        className="btn btn-ghost py-1"
                        onClick={() => setConfirming(null)}
                      >
                        取消
                      </button>
                      <button
                        type="button"
                        className="btn btn-primary py-1"
                        onClick={() => {
                          setConfirming(null);
                          onDelete(job.key);
                        }}
                      >
                        確定刪除
                      </button>
                    </div>
                  </td>
                </tr>
              ) : null,
              open ? (
                <tr key={`${job.key}-editor`}>
                  <td colSpan={4} className="pb-3">
                    <div className="mb-2 flex items-center justify-between gap-2 border-b border-slate-200 dark:border-night-border">
                      <div
                        role="tablist"
                        aria-label={`${job.label} 設定`}
                        className="flex gap-1"
                      >
                        {(
                          [
                            ["schedule", "排程"],
                            ["notify", `通知（${job.notifications.length}）`],
                          ] as const
                        ).map(([key, label]) => (
                          <button
                            key={key}
                            type="button"
                            role="tab"
                            aria-selected={openTab === key}
                            className={`-mb-px border-b-2 px-3 py-1 text-xs transition ${
                              openTab === key
                                ? "border-emerald-600 text-emerald-700 dark:border-emerald-400 dark:text-emerald-400"
                                : "border-transparent text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200"
                            }`}
                            onClick={() => setOpenTab(key)}
                          >
                            {label}
                          </button>
                        ))}
                      </div>

                      <button
                        type="button"
                        className="btn btn-ghost -mb-px py-1 text-xs"
                        onClick={() => onToggleEditor(job.key)}
                      >
                        收起
                      </button>
                    </div>

                    <div role="tabpanel">
                      {openTab === "schedule" ? (
                        <div className="space-y-4">
                          <ScheduleEditor
                            job={job}
                            busy={busy}
                            onSave={(payload) => onSaveSchedule(job.key, payload)}
                            onClose={() => onToggleEditor(job.key)}
                          />
                          <section className="border-t border-slate-200 pt-3 dark:border-night-border">
                            <h4 className="mb-2 text-sm font-medium">前置任務</h4>
                            <JobTriggerEditor
                              job={job}
                              jobs={jobs}
                              busy={busy}
                              onSave={(trigger) => onSaveTrigger(job.key, trigger)}
                            />
                          </section>
                        </div>
                      ) : (
                        <JobNotifications
                          job={job}
                          busy={busy}
                          smtpConfigured={smtpConfigured}
                          cooldownMinutes={cooldownMinutes}
                          onAdd={(email) => onAddNotification(job.key, email)}
                          onToggle={(email, enabled) =>
                            onToggleNotification(job.key, email, enabled)
                          }
                          onRemove={(email) => onRemoveNotification(job.key, email)}
                          onTest={(email) => onTestNotification(job.key, email)}
                          onSaveSettings={(minutes) =>
                            onSaveNotificationSettings(job.key, minutes)
                          }
                        />
                      )}
                    </div>
                  </td>
                </tr>
              ) : null,
            ];
          })}
        </tbody>
      </table>
    </div>
  );
}

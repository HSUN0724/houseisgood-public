"use client";

import {
  formatClock,
  formatDuration,
  isActiveStatus,
  JOB_STATUS_TONE,
  type JobDetail,
  type JobRun,
} from "@/lib/admin-jobs";

/**
 * 最近的執行紀錄。點「輸出」會展開 `log_tail`（後端只保留最後幾百行）。
 */
export function JobHistory({
  runs,
  detail,
  onSelect,
  canRun,
  onCancel,
}: {
  runs: JobRun[];
  detail: JobDetail | null;
  onSelect: (jobId: number) => void;
  canRun: boolean;
  onCancel: (jobId: number) => void;
}) {
  if (runs.length === 0) {
    return (
      <p className="text-sm text-slate-500 dark:text-slate-400">
        還沒有任何執行紀錄。
      </p>
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-xs text-slate-500 dark:text-slate-400">
            <th scope="col" className="py-1 pr-3 font-medium">
              狀態
            </th>
            <th scope="col" className="py-1 pr-3 font-medium">
              任務
            </th>
            <th scope="col" className="py-1 pr-3 font-medium">
              時間
            </th>
            <th scope="col" className="py-1 pr-3 text-right font-medium">
              耗時
            </th>
            <th scope="col" className="py-1 pr-3 font-medium">
              通知
            </th>
            <th scope="col" className="py-1 pr-3 font-medium">
              訊息
            </th>
            <th scope="col" className="py-1" />
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 dark:divide-night-border">
          {runs.map((run) => {
            const tone = JOB_STATUS_TONE[run.status];
            const expanded = detail?.id === run.id;
            return [
              <tr key={run.id}>
                <td className="py-2 pr-3">
                  <span
                    className={`rounded-full px-2 py-0.5 text-xs font-medium ${tone.badge}`}
                  >
                    {tone.label}
                  </span>
                </td>
                <td className="py-2 pr-3 text-slate-700 dark:text-slate-200">
                  <span className="mr-1 font-mono text-[11px] text-slate-400">
                    #{run.key}
                  </span>
                  {run.label}
                  {!run.known && (
                    <span className="ml-1 text-xs text-slate-400">（已移除）</span>
                  )}
                  {run.triggered_by_job_id != null && (
                    <p className="text-[11px] text-emerald-700 dark:text-emerald-400">
                      由 #{run.triggered_by_job_id} 觸發
                    </p>
                  )}
                  {!!Object.keys(run.params ?? {}).length && (
                    <p className="mt-0.5 flex flex-wrap gap-1">
                      {Object.entries(run.params ?? {}).map(([name, value]) => (
                        <span
                          key={name}
                          className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-600 dark:bg-white/10 dark:text-slate-300"
                        >
                          {name}={String(value)}
                        </span>
                      ))}
                    </p>
                  )}
                </td>
                <td className="py-2 pr-3 tabular-nums text-slate-500 dark:text-slate-400">
                  {formatClock(run.requested_at)}
                </td>
                <td className="py-2 pr-3 text-right tabular-nums text-slate-500 dark:text-slate-400">
                  {formatDuration(run.duration_seconds)}
                </td>
                <td className="py-2 pr-3 whitespace-nowrap">
                  <NotificationBadge run={run} />
                </td>
                <td className="py-2 pr-3 text-xs text-slate-500 dark:text-slate-400">
                  {run.message ?? ""}
                </td>
                <td className="py-2 text-right">
                  <button
                    type="button"
                    className="btn btn-ghost py-1"
                    onClick={() => onSelect(run.id)}
                    aria-expanded={expanded}
                  >
                    {expanded ? "收起" : "輸出"}
                  </button>
                  {canRun && isActiveStatus(run.status) && (
                    <button
                      type="button"
                      className="btn btn-ghost ml-1 py-1"
                      onClick={() => onCancel(run.id)}
                      disabled={run.cancel_requested}
                    >
                      {run.cancel_requested ? "取消中…" : "取消"}
                    </button>
                  )}
                </td>
              </tr>,
              expanded ? (
                <tr key={`${run.id}-log`}>
                  <td colSpan={7} className="pb-3">
                    <pre className="max-h-64 overflow-auto rounded-lg bg-slate-900 p-3 text-xs leading-relaxed text-slate-100">
                      {detail?.log_tail || "（沒有輸出）"}
                    </pre>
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

function NotificationBadge({ run }: { run: JobRun }) {
  if (run.alert_error) {
    return (
      <span
        title={run.alert_error}
        className="rounded-full bg-rose-50 px-2 py-0.5 text-xs font-medium text-rose-700 dark:bg-rose-500/10 dark:text-rose-300"
      >
        寄送失敗
      </span>
    );
  }

  if (run.alert_sent_at) {
    return (
      <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300">
        已通知 {formatClock(run.alert_sent_at)}
      </span>
    );
  }

  // 成功／取消的任務本來就不寄；失敗但沒寄代表沒有收件人或冷卻中。
  return <span className="text-xs text-slate-300">—</span>;
}

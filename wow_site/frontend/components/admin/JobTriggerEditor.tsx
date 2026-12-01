"use client";

import { useState } from "react";

import type { JobDefinition, JobEdge } from "@/lib/admin-jobs";

const CONDITIONS: { value: JobEdge["condition"]; label: string }[] = [
  { value: "success", label: "成功後" },
  { value: "failure", label: "失敗後" },
  { value: "always", label: "不論結果" },
];

/**
 * 前置任務：在「被觸發的任務」身上設定一個來源。
 *
 * 例如在 B 選「A／成功後」，代表 A 成功後會把 B 排進佇列。A 仍然可以同時
 * 觸發其他任務；一個任務最多一個前置（DB 有唯一約束）。
 */
export function JobTriggerEditor({
  job,
  jobs,
  busy,
  error,
  onSave,
}: {
  job: JobDefinition;
  jobs: JobDefinition[];
  busy: boolean;
  error?: string;
  onSave: (trigger: JobEdge | null) => void;
}) {
  const [source, setSource] = useState<number | "">(job.trigger?.key ?? "");
  const [condition, setCondition] = useState<JobEdge["condition"]>(
    job.trigger?.condition ?? "success"
  );
  const candidates = jobs.filter((item) => item.key !== job.key);

  return (
    <form
      className="space-y-2"
      onSubmit={(event) => {
        event.preventDefault();
        onSave(source ? { key: source, condition } : null);
      }}
    >
      <p className="text-xs text-slate-500 dark:text-slate-400">
        前置任務完成且符合條件時，本任務會自動排進佇列（用手動或排程時的參數）。
        留空表示只能手動或排程觸發。
      </p>

      <div className="flex flex-wrap items-center gap-2">
        <select
          className="input py-1"
          aria-label="前置任務"
          value={source}
          onChange={(event) =>
            setSource(event.target.value === "" ? "" : Number(event.target.value))
          }
        >
          <option value="">（沒有前置）</option>
          {candidates.map((item) => (
            <option key={item.key} value={item.key}>
              #{item.key} {item.label}
            </option>
          ))}
        </select>
        <select
          className="input py-1"
          aria-label="觸發條件"
          value={condition}
          disabled={!source}
          onChange={(event) =>
            setCondition(event.target.value as JobEdge["condition"])
          }
        >
          {CONDITIONS.map((item) => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </select>
      </div>

      {error && (
        <p role="alert" className="text-xs text-rose-600 dark:text-rose-400">
          {error}
        </p>
      )}

      <button type="submit" className="btn btn-primary py-1" disabled={busy}>
        {busy ? "儲存中…" : "儲存前置任務"}
      </button>
    </form>
  );
}

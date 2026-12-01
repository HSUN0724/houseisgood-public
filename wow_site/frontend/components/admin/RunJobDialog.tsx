"use client";

import { useMemo, useState } from "react";

import {
  cleanParams,
  commandPreview,
  initialParams,
  ParamField,
} from "@/components/admin/BatchParams";
import type { BatchInfo, JobDefinition } from "@/lib/admin-jobs";

/**
 * 立即執行：可以先改參數，只影響這一次，不會寫回任務定義。
 * 後端仍會依表頭驗證並寫入 `wow.admin_job.params` 快照。
 */
export function RunJobDialog({
  job,
  batches,
  busy,
  error,
  onSubmit,
  onClose,
}: {
  job: JobDefinition;
  batches: BatchInfo[];
  busy: boolean;
  error: string;
  onSubmit: (params: Record<string, unknown>) => void;
  onClose: () => void;
}) {
  const batch = useMemo(
    () => batches.find((item) => item.module === job.script),
    [batches, job.script]
  );
  const [params, setParams] = useState<Record<string, unknown>>(() =>
    initialParams(batch, job.params)
  );

  if (!batch) {
    return (
      <div className="space-y-2">
        <p className="text-sm text-rose-600 dark:text-rose-400">
          找不到 {job.script} 的表頭，這個任務可能已無法執行。
        </p>
        <button type="button" className="btn btn-ghost py-1" onClick={onClose}>
          關閉
        </button>
      </div>
    );
  }

  return (
    <form
      className="space-y-3"
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit(cleanParams(batch, params));
      }}
    >
      <p className="text-xs text-slate-500 dark:text-slate-400">
        這次執行可以先改參數，只影響這一次；排程與下次執行仍用任務設定。
      </p>

      {!!batch.params.length && (
        <div className="grid gap-2 sm:grid-cols-2">
          {batch.params.map((param) => (
            <ParamField
              key={param.name}
              param={param}
              value={params[param.name]}
              onChange={(value) =>
                setParams((current) => ({ ...current, [param.name]: value }))
              }
            />
          ))}
        </div>
      )}

      <p className="rounded-lg bg-slate-50 px-3 py-2 font-mono text-[11px] break-all text-slate-500 dark:bg-white/5">
        {commandPreview(batch, params)}
      </p>

      {error && (
        <p role="alert" className="text-xs text-rose-600 dark:text-rose-400">
          {error}
        </p>
      )}

      <div className="flex items-center gap-2">
        <button type="submit" className="btn btn-primary py-1" disabled={busy}>
          {busy ? "排入中…" : "以這些參數執行"}
        </button>
        <button type="button" className="btn btn-ghost py-1" onClick={onClose}>
          取消
        </button>
      </div>
    </form>
  );
}

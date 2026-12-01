"use client";

import { useEffect, useMemo, useState } from "react";

import {
  cleanParams,
  commandPreview,
  initialParams,
  ParamField,
} from "@/components/admin/BatchParams";
import type { BatchInfo, JobDefinition } from "@/lib/admin-jobs";

export type DefinitionFormValues = {
  script: string;
  params: Record<string, unknown>;
  label: string;
  description: string;
  estimated_seconds: number;
  timeout_seconds: number;
  default_every_minutes: number;
  enabled: boolean;
};

/**
 * 新增／編輯任務的表單。
 *
 * 新增時從 `scripts/` 的批次表頭帶出參數欄位與預設值；指令、runner 與逾時
 * 上限都由表頭決定。編輯時模組與 key 不可改（歷史紀錄靠 key 對應），
 * 但參數值可以調整。
 */
export function JobDefinitionForm({
  mode,
  definition,
  batches,
  busy,
  error,
  onSubmit,
  onClose,
}: {
  mode: "create" | "edit";
  definition?: JobDefinition;
  batches: BatchInfo[];
  busy: boolean;
  error: string;
  onSubmit: (values: DefinitionFormValues) => void;
  onClose: () => void;
}) {
  const [script, setScript] = useState(
    definition?.script ?? batches[0]?.module ?? ""
  );
  const spec = useMemo(
    () => batches.find((item) => item.module === script),
    [batches, script]
  );

  const [label, setLabel] = useState(definition?.label ?? "");
  const [description, setDescription] = useState(definition?.description ?? "");
  const [params, setParams] = useState<Record<string, unknown>>(() =>
    initialParams(spec, definition?.params)
  );
  const [estimated, setEstimated] = useState(
    String(definition?.estimated_seconds ?? spec?.estimated_seconds ?? 60)
  );
  const [timeout, setTimeoutValue] = useState(
    String(definition?.timeout_seconds ?? Math.min(spec?.timeout_seconds ?? 600, 600))
  );
  const [everyMinutes, setEveryMinutes] = useState(
    String(definition?.schedule.every_minutes ?? spec?.default_every_minutes ?? 60)
  );
  const [enabled, setEnabled] = useState(definition?.enabled ?? true);

  // 換批次時重置參數與預設值（使用者手動改過 key 就不再覆蓋）。
  useEffect(() => {
    if (mode !== "create" || !spec) return;
    setParams(initialParams(spec));
    setEstimated(String(spec.estimated_seconds));
    setTimeoutValue(String(Math.min(spec.timeout_seconds, 600)));
    setEveryMinutes(String(spec.default_every_minutes));
  }, [mode, spec]);

  function submit(event: React.FormEvent) {
    event.preventDefault();
    onSubmit({
      script,
      params: cleanParams(spec, params),
      label,
      description,
      estimated_seconds: Number(estimated) || 0,
      timeout_seconds: Number(timeout) || 1,
      default_every_minutes: Number(everyMinutes) || 60,
      enabled,
    });
  }

  return (
    <form
      onSubmit={submit}
      className="space-y-3 rounded-xl border border-slate-200 p-3 dark:border-night-border"
    >
      <p className="text-xs text-slate-500 dark:text-slate-400">
        {mode === "create"
          ? "只能挑 scripts/ 裡自帶表頭的批次；參數欄位與上限都來自表頭。"
          : "模組與 key 建立後不可改；需要換批次請建立新任務。"}
      </p>

      {mode === "create" ? (
        <label className="block text-xs text-slate-600 dark:text-slate-300">
          批次
          <select
            className="input mt-1"
            value={script}
            onChange={(event) => setScript(event.target.value)}
          >
            {batches.map((item) => (
              <option key={item.module} value={item.module}>
                {item.label}（{item.module}）
              </option>
            ))}
          </select>
          {spec?.summary && (
            <span className="mt-0.5 block text-[11px] text-slate-400">
              {spec.summary}
            </span>
          )}
        </label>
      ) : (
        <p className="font-mono text-xs text-slate-400">
          #{definition?.key} · {definition?.script}
        </p>
      )}

      {!!spec?.params.length && (
        <fieldset className="space-y-2 rounded-xl bg-slate-50 p-3 dark:bg-white/5">
          <legend className="text-xs font-medium text-slate-500 dark:text-slate-400">
            參數
          </legend>
          <div className="grid gap-2 sm:grid-cols-2">
            {spec.params.map((param) => (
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
        </fieldset>
      )}

      {mode === "edit" && definition?.params_error && (
        <p role="alert" className="text-xs text-rose-600 dark:text-rose-400">
          {definition.params_error}
        </p>
      )}

      <label className="block text-xs text-slate-600 dark:text-slate-300">
        名稱
        <input
          className="input mt-1"
          value={label}
          aria-label="名稱"
          onChange={(event) => setLabel(event.target.value)}
          required
        />
      </label>

      <label className="block text-xs text-slate-600 dark:text-slate-300">
        說明
        <input
          className="input mt-1"
          value={description}
          aria-label="說明"
          onChange={(event) => setDescription(event.target.value)}
        />
      </label>

      <div className="grid gap-2 sm:grid-cols-3">
        <label className="text-xs text-slate-600 dark:text-slate-300">
          預估秒數
          <input
            className="input mt-1"
            type="number"
            min={0}
            value={estimated}
            aria-label="預估秒數"
            onChange={(event) => setEstimated(event.target.value)}
          />
        </label>
        <label className="text-xs text-slate-600 dark:text-slate-300">
          逾時秒數
          <input
            className="input mt-1"
            type="number"
            min={1}
            max={spec?.timeout_seconds}
            value={timeout}
            aria-label="逾時秒數"
            onChange={(event) => setTimeoutValue(event.target.value)}
          />
          {spec && (
            <span className="mt-0.5 block text-[11px] text-slate-400">
              上限 {spec.timeout_seconds} 秒
            </span>
          )}
        </label>
        <label className="text-xs text-slate-600 dark:text-slate-300">
          預設排程間隔（分）
          <input
            className="input mt-1"
            type="number"
            min={1}
            max={1440}
            value={everyMinutes}
            aria-label="預設排程間隔"
            onChange={(event) => setEveryMinutes(event.target.value)}
          />
        </label>
      </div>

      <p className="rounded-lg bg-slate-50 px-3 py-2 font-mono text-[11px] break-all text-slate-500 dark:bg-white/5">
        {mode === "edit"
          ? definition?.command
          : commandPreview(spec, params) || "（這個批次沒有參數）"}
      </p>

      {mode === "edit" && (
        <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
          <input
            type="checkbox"
            checked={enabled}
            onChange={(event) => setEnabled(event.target.checked)}
          />
          啟用（停用後不會出現在執行按鈕，也不會被排程觸發）
        </label>
      )}

      {error && (
        <p role="alert" className="text-xs text-rose-600 dark:text-rose-400">
          {error}
        </p>
      )}

      <div className="flex items-center gap-2">
        <button type="submit" className="btn btn-primary py-1" disabled={busy}>
          {busy ? "儲存中…" : mode === "create" ? "建立任務" : "儲存"}
        </button>
        <button type="button" className="btn btn-ghost py-1" onClick={onClose}>
          取消
        </button>
      </div>
    </form>
  );
}

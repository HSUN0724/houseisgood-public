"use client";

import type { BatchInfo, BatchParam } from "@/lib/admin-jobs";

/** 初始值：有 default 用 default，否則空的（必填欄位留給使用者填）。 */
export function initialParams(
  batch: BatchInfo | undefined,
  values?: Record<string, unknown>
) {
  const result: Record<string, unknown> = {};
  for (const param of batch?.params ?? []) {
    if (values && param.name in values) {
      result[param.name] = values[param.name];
    } else if (param.default !== null && param.default !== undefined) {
      result[param.name] = param.default;
    } else {
      result[param.name] = param.type === "bool" ? false : "";
    }
  }
  return result;
}

/** 把畫面值轉成 API 要的形狀；空白的非必填欄位直接省略，讓表頭套預設值。 */
export function cleanParams(
  batch: BatchInfo | undefined,
  values: Record<string, unknown>
) {
  const result: Record<string, unknown> = {};
  for (const param of batch?.params ?? []) {
    const value = values[param.name];
    if (value === "" || value === undefined || value === null) {
      if (param.required) result[param.name] = value ?? "";
      continue;
    }
    result[param.name] = value;
  }
  return result;
}

/** 與後端 `command_preview` 相同的格式，讓使用者核對實際指令。 */
export function commandPreview(
  batch: BatchInfo | undefined,
  values: Record<string, unknown>
) {
  if (!batch) return "";
  const parts = ["python", "-m", batch.module];
  for (const param of batch.params) {
    const value = values[param.name];
    if (value === "" || value === undefined || value === null) continue;
    const flag = `--${param.name.replace(/_/g, "-")}`;
    if (param.type === "bool") {
      parts.push(value ? flag : `--no-${param.name.replace(/_/g, "-")}`);
    } else {
      parts.push(flag, String(value));
    }
  }
  return parts.join(" ");
}

export function ParamField({
  param,
  value,
  onChange,
}: {
  param: BatchParam;
  value: unknown;
  onChange: (value: unknown) => void;
}) {
  const hint = [
    param.min !== null ? `最小 ${param.min}` : "",
    param.max !== null ? `最大 ${param.max}` : "",
  ]
    .filter(Boolean)
    .join("、");

  if (param.type === "bool") {
    return (
      <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
        <input
          type="checkbox"
          aria-label={param.label}
          checked={!!value}
          onChange={(event) => onChange(event.target.checked)}
        />
        {param.label}
        {param.help && (
          <span className="text-[11px] text-slate-400">（{param.help}）</span>
        )}
      </label>
    );
  }

  return (
    <label className="text-xs text-slate-600 dark:text-slate-300">
      {param.label}
      {param.required && <span className="ml-1 text-rose-500">*</span>}
      {param.type === "choice" ? (
        <select
          className="input mt-1"
          aria-label={param.label}
          value={String(value ?? "")}
          onChange={(event) => onChange(event.target.value)}
        >
          <option value="">（請選擇）</option>
          {param.choices.map((choice) => (
            <option key={choice} value={choice}>
              {choice}
            </option>
          ))}
        </select>
      ) : (
        <input
          className="input mt-1"
          aria-label={param.label}
          type={param.type === "int" || param.type === "float" ? "number" : "text"}
          step={param.type === "float" ? "any" : undefined}
          min={param.min ?? undefined}
          max={param.max ?? undefined}
          value={String(value ?? "")}
          onChange={(event) => {
            const raw = event.target.value;
            if (param.type === "int" || param.type === "float") {
              onChange(raw === "" ? "" : Number(raw));
            } else {
              onChange(raw);
            }
          }}
        />
      )}
      {(param.help || hint) && (
        <span className="mt-0.5 block text-[11px] text-slate-400">
          {[param.help, hint].filter(Boolean).join("；")}
        </span>
      )}
    </label>
  );
}

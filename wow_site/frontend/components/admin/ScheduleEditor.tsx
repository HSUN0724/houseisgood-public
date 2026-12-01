"use client";

import { useEffect, useState } from "react";

import {
  describeRecurrence,
  formatClock,
  previewSchedule,
  toggleNumber,
  type JobDefinition,
  type Recurrence,
  type ScheduleKind,
} from "@/lib/admin-jobs";

type Mode = "off" | "interval" | "calendar";

export type SchedulePayload = {
  enabled: boolean;
  kind: ScheduleKind;
  every_minutes?: number | null;
  recurrence?: Recurrence | null;
};

const MONTHS = range(1, 12);
const DAYS = range(1, 31);
const HOURS = range(0, 23);
const MINUTES = range(0, 59);

const EMPTY_RECURRENCE: Recurrence = {
  months: [],
  days: [],
  hours: [3],
  minutes: [0],
};

/**
 * 展開在任務列底下的排程編輯器。
 *
 * 「下次執行」交給後端算（`POST /api/admin/jobs/schedule-preview`），
 * 規則只有一份：`backend/jobs/schedule.py`。前端不自己推日期，否則遇到
 * 2/29、小月這些邊界一定會跟後端算出不同的答案。
 */
export function ScheduleEditor({
  job,
  busy,
  onSave,
  onClose,
}: {
  job: JobDefinition;
  busy: boolean;
  onSave: (payload: SchedulePayload) => void;
  onClose: () => void;
}) {
  const [mode, setMode] = useState<Mode>(
    job.schedule.enabled ? job.schedule.kind : "off"
  );
  const [everyMinutes, setEveryMinutes] = useState(
    String(job.schedule.every_minutes ?? 5)
  );
  const [recurrence, setRecurrence] = useState<Recurrence>(
    job.schedule.recurrence ?? EMPTY_RECURRENCE
  );
  const [preview, setPreview] = useState<{ next_runs: string[]; warning: string | null } | null>(
    null
  );
  const [previewError, setPreviewError] = useState("");

  // 輸入停下 400ms 才問後端，避免每點一個 chip 就打一次 API。
  useEffect(() => {
    if (mode === "off") {
      setPreview(null);
      setPreviewError("");
      return;
    }

    let active = true;
    const timer = window.setTimeout(() => {
      const request =
        mode === "interval"
          ? { kind: "interval" as const, every_minutes: Number(everyMinutes) || 1 }
          : { kind: "calendar" as const, recurrence };

      previewSchedule(request)
        .then((result) => {
          if (!active) return;
          setPreview(result);
          setPreviewError("");
        })
        .catch((error: unknown) => {
          if (!active) return;
          setPreview(null);
          setPreviewError((error as Error).message);
        });
    }, 400);

    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [mode, everyMinutes, recurrence]);

  function save() {
    if (mode === "off") {
      onSave({
        enabled: false,
        kind: "interval",
        every_minutes: Number(everyMinutes) || 1,
      });
      return;
    }
    if (mode === "interval") {
      onSave({
        enabled: true,
        kind: "interval",
        every_minutes: Number(everyMinutes) || 1,
      });
      return;
    }
    onSave({ enabled: true, kind: "calendar", recurrence });
  }

  return (
    <div className="space-y-3 rounded-xl bg-slate-50 p-3 dark:bg-white/5">
      <fieldset className="flex flex-wrap items-center gap-4 text-xs">
        <legend className="sr-only">排程方式</legend>
        <label className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300">
          <input
            type="radio"
            name={`mode-${job.key}`}
            checked={mode === "off"}
            onChange={() => setMode("off")}
          />
          停用
        </label>
        <label className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300">
          <input
            type="radio"
            name={`mode-${job.key}`}
            checked={mode === "interval"}
            onChange={() => setMode("interval")}
          />
          每隔
          <input
            className="input w-16 py-1"
            type="number"
            min={1}
            max={1440}
            aria-label="間隔分鐘"
            value={everyMinutes}
            onChange={(event) => setEveryMinutes(event.target.value)}
          />
          分鐘
        </label>
        <label className="flex items-center gap-1.5 text-slate-600 dark:text-slate-300">
          <input
            type="radio"
            name={`mode-${job.key}`}
            checked={mode === "calendar"}
            onChange={() => setMode("calendar")}
          />
          指定時間
        </label>
      </fieldset>

      {mode === "calendar" && (
        <div className="space-y-1.5">
          <Chips
            label="月"
            options={MONTHS}
            values={recurrence.months}
            onChange={(months) => setRecurrence({ ...recurrence, months })}
          />
          <Chips
            label="日"
            options={DAYS}
            values={recurrence.days}
            onChange={(days) => setRecurrence({ ...recurrence, days })}
          />
          <Chips
            label="時"
            options={HOURS}
            values={recurrence.hours}
            onChange={(hours) => setRecurrence({ ...recurrence, hours })}
          />
          <Chips
            label="分"
            options={MINUTES}
            values={recurrence.minutes}
            pad
            onChange={(minutes) => setRecurrence({ ...recurrence, minutes })}
          />
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3 text-xs">
        {mode !== "off" && previewError && (
          <span role="alert" className="text-rose-600 dark:text-rose-400">
            {previewError}
          </span>
        )}
        {mode !== "off" && preview?.warning && (
          <span role="alert" className="text-rose-600 dark:text-rose-400">
            {preview.warning}
          </span>
        )}
        {mode !== "off" && preview && !preview.warning && (
          <span className="text-slate-600 dark:text-slate-300" role="status">
            下次執行：
            {preview.next_runs.map((iso) => formatClock(iso)).join("、")}
          </span>
        )}
        {mode === "calendar" && (
          <span className="text-slate-400">{describeRecurrence(recurrence)}</span>
        )}
      </div>

      <div className="flex items-center gap-2">
        <button type="button" className="btn btn-primary py-1" onClick={save} disabled={busy}>
          {busy ? "儲存中…" : "儲存排程"}
        </button>
        <button type="button" className="btn btn-ghost py-1" onClick={onClose}>
          取消
        </button>
      </div>
    </div>
  );
}

function Chips({
  label,
  options,
  values,
  onChange,
  pad = false,
}: {
  label: string;
  options: number[];
  values: number[];
  onChange: (values: number[]) => void;
  pad?: boolean;
}) {
  return (
    <div className="flex flex-wrap items-center gap-1">
      <span className="w-6 shrink-0 text-xs text-slate-500 dark:text-slate-400">
        {label}
      </span>
      <button
        type="button"
        aria-label={`${label} 全部`}
        aria-pressed={values.length === 0}
        className={chipClass(values.length === 0)}
        onClick={() => onChange([])}
      >
        全部
      </button>
      {options.map((value) => {
        const active = values.includes(value);
        return (
          <button
            key={value}
            type="button"
            aria-label={`${label} ${value}`}
            aria-pressed={active}
            className={chipClass(active)}
            onClick={() => onChange(toggleNumber(values, value))}
          >
            {pad ? String(value).padStart(2, "0") : value}
          </button>
        );
      })}
    </div>
  );
}

function chipClass(active: boolean): string {
  return `min-w-6 rounded-md px-1.5 py-0.5 text-xs tabular-nums transition ${
    active
      ? "bg-emerald-600 text-white"
      : "bg-white text-slate-600 hover:bg-slate-100 dark:bg-white/10 dark:text-slate-300 dark:hover:bg-white/20"
  }`;
}

function range(from: number, to: number): number[] {
  return Array.from({ length: to - from + 1 }, (_, index) => from + index);
}

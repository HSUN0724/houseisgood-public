"use client";

import type { Role } from "@/lib/search-form";

export function NecessaryButton({
  label,
  active,
  onClick,
}: {
  label: string;
  active: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={`min-h-10 rounded-lg border px-2.5 py-2 text-left text-xs font-medium transition ${
        active
          ? "border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/15 dark:text-amber-200"
          : "border-slate-200 bg-white text-slate-600 hover:border-slate-300 dark:border-night-border dark:bg-night-card dark:text-slate-300 dark:hover:border-slate-500"
      }`}
    >
      <span className="flex items-center justify-between gap-2">
        <span>{label}</span>
        <span className="text-[10px] font-semibold">
          {active ? "必要" : "無"}
        </span>
      </span>
    </button>
  );
}

const ROLE_LABELS: Record<Role, string> = {
  "": "不在意",
  preferred: "加分",
  required: "必要",
};

export function TriStateButton({
  label,
  role,
  onClick,
}: {
  label: string;
  role: Role;
  onClick: () => void;
}) {
  const className =
    role === "preferred"
      ? "border-emerald-300 bg-emerald-50 text-emerald-900 dark:border-emerald-500/40 dark:bg-emerald-500/15 dark:text-emerald-200"
      : role === "required"
        ? "border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/15 dark:text-amber-200"
        : "border-slate-200 bg-white text-slate-600 hover:border-slate-300 dark:border-night-border dark:bg-night-card dark:text-slate-300 dark:hover:border-slate-500";
  return (
    <button
      type="button"
      aria-label={`${label}：目前${ROLE_LABELS[role]}，點擊切換`}
      onClick={onClick}
      className={`min-h-10 rounded-lg border px-2.5 py-2 text-left text-xs font-medium transition ${className}`}
    >
      <span className="flex items-center justify-between gap-2">
        <span>{label}</span>
        <span className="text-[10px] font-semibold">{ROLE_LABELS[role]}</span>
      </span>
    </button>
  );
}

/** 下拉可選的「至少」數量；最後一項代表該數量以上。 */
const ROOM_OPTION_VALUES = [1, 2, 3, 4, 5] as const;

/**
 * 格局的單一維度（房／廳／衛）下拉選單。
 * 選了即套用；空字串代表不限。
 */
export function RoomSelect({
  label,
  unit,
  value,
  onChange,
}: {
  label: string;
  unit: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <label className="block rounded-lg border border-slate-200 p-2 dark:border-night-border">
      <span className="mb-1 block text-center text-xs font-medium text-slate-600 dark:text-slate-300">
        {label}
      </span>
      <select
        aria-label={`${label}至少數量`}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="w-full rounded-md border border-slate-200 bg-white px-1.5 py-1.5 text-center text-xs text-slate-800 focus:border-emerald-600 dark:border-white/15 dark:bg-night-soft dark:text-slate-100"
      >
        <option value="">不限</option>
        {ROOM_OPTION_VALUES.map((option) => (
          <option key={option} value={option}>
            {option === 5 ? `5 ${unit}以上` : `${option} ${unit}`}
          </option>
        ))}
      </select>
    </label>
  );
}

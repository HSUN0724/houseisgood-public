"use client";

import { useId, type ReactNode } from "react";

export function FilterSection({
  title,
  hint,
  required,
  preferred,
  open,
  onToggle,
  children,
}: {
  title: string;
  hint: string;
  required: number;
  preferred: number;
  open: boolean;
  onToggle: () => void;
  children: ReactNode;
}) {
  const contentId = useId();
  const countParts = [
    required > 0 ? `必要 ${required}` : null,
    preferred > 0 ? `偏好 ${preferred}` : null,
  ].filter((item): item is string => item !== null);
  const count = countParts.length > 0 ? countParts.join(" · ") : "未設定";

  return (
    <div className="rounded-xl border border-slate-200 bg-white dark:border-night-border dark:bg-night-card">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={contentId}
        onClick={onToggle}
        className="flex w-full flex-wrap items-center gap-x-2 gap-y-1 rounded-xl px-3 py-2.5 text-left text-sm font-medium text-slate-800 dark:text-slate-100"
      >
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth={2}
          className={`h-4 w-4 shrink-0 text-slate-400 transition-transform duration-200 dark:text-slate-500 ${
            open ? "rotate-90" : ""
          }`}
          aria-hidden="true"
        >
          <path d="m9 6 6 6-6 6" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        <span>{title}</span>
        <span className="text-xs font-normal text-slate-500 dark:text-slate-400">{count}</span>
      </button>
      <div
        id={contentId}
        className={`grid transition-[grid-template-rows] duration-300 ease-out ${
          open ? "grid-rows-[1fr]" : "grid-rows-[0fr]"
        }`}
      >
        <div className="overflow-hidden">
          <div
            inert={!open}
            className="space-y-2 border-t border-slate-100 px-3 py-3 dark:border-white/10"
          >
            <p className="text-xs text-slate-500 dark:text-slate-400">{hint}</p>
            {children}
          </div>
        </div>
      </div>
    </div>
  );
}

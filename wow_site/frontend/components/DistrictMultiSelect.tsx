"use client";

import { useEffect, useRef, useState } from "react";
import { DISTRICTS_BY_CITY, type HomeCity } from "@/lib/districts-by-city";

const CITY_LABELS: Record<HomeCity, string> = {
  台北市: "臺北市",
  新北市: "新北市",
};

/** 依縣市分組的行政區多選下拉；選取即時回傳，完成選擇只收合。 */
export function DistrictMultiSelect({
  value,
  onChange,
}: {
  value: string[];
  onChange: (districts: string[]) => void;
}) {
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: PointerEvent) => {
      if (!wrap.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  const summary =
    value.length === 0
      ? "全部行政區"
      : value.length <= 2
        ? value.join("、")
        : `${value.length} 個行政區`;
  const visible = value.length > 2 ? value.slice(0, 2) : value;
  const hidden = value.length - visible.length;

  function toggle(district: string) {
    onChange(
      value.includes(district)
        ? value.filter((item) => item !== district)
        : [...value, district]
    );
  }

  return (
    <div ref={wrap} className="relative">
      <button
        type="button"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-label={`行政區：${summary}`}
        onClick={() => setOpen(!open)}
        className="input flex min-h-[2.5rem] items-center justify-between gap-2 py-1.5 text-left text-sm"
      >
        <span className="flex min-w-0 flex-1 flex-wrap items-center gap-1.5">
          {value.length === 0 ? (
            <span className="text-slate-400 dark:text-slate-400">
              選擇行政區
            </span>
          ) : (
            <>
              {visible.map((district) => (
                <span
                  key={district}
                  className="chip chip-on cursor-default px-2.5 py-1 text-xs"
                >
                  {district}
                </span>
              ))}
              {hidden > 0 && (
                <span className="text-xs text-slate-500 dark:text-slate-400">
                  +{hidden}
                </span>
              )}
            </>
          )}
        </span>
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth={1.8}
          className={`h-4 w-4 shrink-0 text-slate-400 transition-transform ${
            open ? "rotate-180" : ""
          }`}
          aria-hidden="true"
        >
          <path d="m6 9 6 6 6-6" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
      {open && (
        <div
          role="dialog"
          aria-label="行政區"
          className="absolute left-0 top-full z-40 mt-2 flex max-h-[60vh] w-[min(24rem,calc(100vw-3rem))] flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xl dark:border-night-border dark:bg-night-card"
        >
          <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-3">
            {(Object.keys(DISTRICTS_BY_CITY) as HomeCity[]).map((city) => (
              <section key={city}>
                <p className="mb-2 text-xs font-semibold text-slate-500 dark:text-slate-400">
                  {CITY_LABELS[city]}
                </p>
                <div
                  role="group"
                  aria-label={`${CITY_LABELS[city]}行政區`}
                  className="grid grid-cols-3 gap-2"
                >
                  {DISTRICTS_BY_CITY[city].map((district) => {
                    const checked = value.includes(district);
                    return (
                      <button
                        key={district}
                        type="button"
                        aria-pressed={checked}
                        className={`chip justify-center px-2 py-1 text-xs ${
                          checked ? "chip-on" : ""
                        }`}
                        onClick={() => toggle(district)}
                      >
                        {district}
                      </button>
                    );
                  })}
                </div>
              </section>
            ))}
          </div>
          <div className="flex items-center justify-between gap-2 border-t border-slate-100 p-3 dark:border-white/10">
            <button
              type="button"
              className="text-xs text-forest underline underline-offset-4 disabled:opacity-50 dark:text-cream"
              disabled={value.length === 0}
              onClick={() => onChange([])}
            >
              清除全部
            </button>
            <button
              type="button"
              className="btn btn-primary px-4 py-1.5 text-xs"
              onClick={() => setOpen(false)}
            >
              完成選擇
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

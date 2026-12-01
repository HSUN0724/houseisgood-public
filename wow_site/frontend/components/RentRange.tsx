"use client";

import {
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type FocusEvent,
} from "react";
import {
  RENT_PRESETS,
  SLIDER_MAX,
  SLIDER_STEP,
  digitsOf,
  formatAmount,
  formatRent,
  fromMaxSlider,
  fromMinSlider,
  matchedPreset,
  rentError,
  toSlider,
} from "@/lib/rent-range";

type Draft = { min: string; max: string };
type Edge = "min" | "max";

export function RentRange({
  min,
  max,
  onApply,
  onChangeMax,
}: {
  min: string;
  max: string;
  onApply: (min: string, max: string) => void;
  onChangeMax: (max: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<Draft>({ min, max });
  const [edge, setEdge] = useState<Edge>("max");
  const [focused, setFocused] = useState<Edge | null>(null);
  // 輸入中保留原始數字，避免千分位把游標推走；失焦後才格式化。
  const [typed, setTyped] = useState<string | null>(null);
  const [above, setAbove] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);

  const error = rentError(draft.min, draft.max);
  const preset = matchedPreset(draft.min, draft.max);
  const minPos = toSlider(draft.min, 0);
  const maxPos = toSlider(draft.max, SLIDER_MAX);
  const barStart = Math.min(minPos, maxPos);
  const barEnd = Math.max(minPos, maxPos);

  useEffect(() => {
    if (!open) return;
    function onPointerDown(event: PointerEvent) {
      if (!wrap.current?.contains(event.target as Node)) setOpen(false);
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key !== "Escape") return;
      event.preventDefault();
      const inside = wrap.current?.contains(document.activeElement);
      setOpen(false);
      if (inside) trigger.current?.focus();
    }
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  // 下方空間不足時往上展開，避免面板被視窗底部截掉。
  useLayoutEffect(() => {
    if (!open) return;
    const rect = trigger.current?.getBoundingClientRect();
    const height = panel.current?.offsetHeight ?? 0;
    if (!rect || height === 0) return;
    const below = window.innerHeight - rect.bottom;
    setAbove(below < height + 16 && rect.top > below);
  }, [open]);

  function openPanel() {
    setDraft({ min, max });
    setEdge("max");
    setOpen(true);
  }

  function apply() {
    if (error) return;
    onApply(draft.min, draft.max);
    setOpen(false);
    trigger.current?.focus();
  }

  function pickPreset(nextMin: number | null, nextMax: number | null) {
    setDraft({
      min: nextMin === null ? "" : String(nextMin),
      max: nextMax === null ? "" : String(nextMax),
    });
  }

  function changeMin(position: number) {
    setEdge("min");
    setDraft((current) => ({
      ...current,
      min: fromMinSlider(position, toSlider(current.max, SLIDER_MAX)),
    }));
  }

  function changeMax(position: number) {
    setEdge("max");
    setDraft((current) => ({
      ...current,
      max: fromMaxSlider(position, toSlider(current.min, 0)),
    }));
  }

  function grabCaret(event: FocusEvent<HTMLInputElement>) {
    const input = event.currentTarget;
    requestAnimationFrame(() =>
      input.setSelectionRange(input.value.length, input.value.length)
    );
  }

  return (
    <div ref={wrap} className="relative">
      <span className="label">
        租金範圍
        {min !== "" && (
          <span className="ml-1 font-normal normal-case tracking-normal text-slate-400 dark:text-slate-500">
            · 下限 {formatAmount(min)} 元
          </span>
        )}
      </span>
      <div className="input flex items-center gap-1.5 py-0 focus-within:border-emerald-600 focus-within:ring-2 focus-within:ring-emerald-600 focus-within:ring-offset-2 focus-within:ring-offset-surface dark:focus-within:border-emerald-500 dark:focus-within:ring-emerald-400 dark:focus-within:ring-offset-night">
        <span className="shrink-0 text-sm text-slate-400 dark:text-slate-500">
          NT$
        </span>
        <input
          inputMode="numeric"
          placeholder="不限"
          aria-label="租金上限"
          className="min-w-0 flex-1 border-0 bg-transparent p-0 py-2 text-right text-sm text-slate-900 shadow-none placeholder:text-slate-400 focus:ring-0 focus-visible:ring-0 focus-visible:ring-offset-0 dark:bg-transparent dark:text-slate-100 dark:placeholder:text-slate-400"
          value={typed ?? formatAmount(max)}
          onFocus={(event) => {
            setTyped(digitsOf(max));
            grabCaret(event);
          }}
          onBlur={() => setTyped(null)}
          onChange={(event) => {
            const next = digitsOf(event.target.value);
            setTyped(next);
            onChangeMax(next);
          }}
        />
        {max !== "" && (
          <span className="shrink-0 text-xs text-slate-400 dark:text-slate-500">
            {min === "" ? "元以下" : "元/月"}
          </span>
        )}
        <button
          ref={trigger}
          type="button"
          aria-haspopup="dialog"
          aria-expanded={open}
          aria-label="詳細租金設定"
          onClick={() => (open ? setOpen(false) : openPanel())}
          className="-mr-2 shrink-0 rounded-md p-1 text-slate-400 transition hover:bg-slate-100 hover:text-slate-600 dark:text-slate-500 dark:hover:bg-white/10 dark:hover:text-slate-200"
        >
          <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth={1.8}
            className={`h-4 w-4 transition-transform duration-200 ${
              open ? "rotate-180" : ""
            }`}
            aria-hidden="true"
          >
            <path d="m6 9 6 6 6-6" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
      </div>

      {open && (
        <div
          ref={panel}
          role="dialog"
          aria-label="租金範圍"
          className={`absolute left-0 z-30 w-full rounded-2xl border border-slate-200 bg-white p-3 shadow-xl dark:border-night-border dark:bg-night-card ${
            above ? "bottom-full mb-2" : "top-full mt-2"
          }`}
        >
          <div className="grid grid-cols-2 gap-2">
            {RENT_PRESETS.map((option) => (
              <button
                key={option.label}
                type="button"
                aria-pressed={preset === option.label}
                className={`chip w-full justify-center px-2 text-xs ${
                  preset === option.label ? "chip-on" : ""
                }`}
                onClick={() => pickPreset(option.min, option.max)}
              >
                {option.label}
              </button>
            ))}
          </div>

          <div className="mt-3 flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
            <span>租金範圍</span>
            <span className="font-semibold text-slate-800 dark:text-slate-100">
              {formatRent(draft.min, draft.max)}
            </span>
          </div>

          <div className="relative mx-3 mt-2 h-11 overflow-visible">
            <div
              className="absolute inset-x-0 top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-slate-200 dark:bg-white/15"
              aria-hidden="true"
            />
            <div
              className="absolute top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-emerald-600 dark:bg-emerald-500"
              style={{
                left: `${(barStart / SLIDER_MAX) * 100}%`,
                right: `${100 - (barEnd / SLIDER_MAX) * 100}%`,
              }}
              aria-hidden="true"
            />
            <input
              type="range"
              className="range-input"
              style={{ zIndex: edge === "min" ? 3 : 2 }}
              min={0}
              max={SLIDER_MAX}
              step={SLIDER_STEP}
              value={minPos}
              aria-label="最低租金"
              aria-valuetext={
                draft.min === "" ? "不限" : `${formatAmount(draft.min)} 元`
              }
              onChange={(event) => changeMin(Number(event.target.value))}
            />
            <span
              className="range-knob"
              style={{ left: `${(minPos / SLIDER_MAX) * 100}%` }}
              aria-hidden="true"
            />
            <input
              type="range"
              className="range-input"
              style={{ zIndex: edge === "max" ? 3 : 2 }}
              min={0}
              max={SLIDER_MAX}
              step={SLIDER_STEP}
              value={maxPos}
              aria-label="最高租金"
              aria-valuetext={
                draft.max === "" ? "不限" : `${formatAmount(draft.max)} 元`
              }
              onChange={(event) => changeMax(Number(event.target.value))}
            />
            <span
              className="range-knob"
              style={{ left: `${(maxPos / SLIDER_MAX) * 100}%` }}
              aria-hidden="true"
            />
          </div>

          <div className="mt-3 grid grid-cols-2 gap-2">
            <label className="block">
              <span className="mb-1 block text-[11px] text-slate-500 dark:text-slate-400">
                最低租金
              </span>
              <span className="relative block">
                <input
                  inputMode="numeric"
                  placeholder="不限"
                  className="input pr-8 text-right"
                  value={focused === "min" ? draft.min : formatAmount(draft.min)}
                  onFocus={(event) => {
                    setFocused("min");
                    grabCaret(event);
                  }}
                  onBlur={() => setFocused(null)}
                  onChange={(event) =>
                    setDraft((current) => ({
                      ...current,
                      min: digitsOf(event.target.value),
                    }))
                  }
                />
                <span className="pointer-events-none absolute inset-y-0 right-2.5 flex items-center text-xs text-slate-400 dark:text-slate-500">
                  元
                </span>
              </span>
            </label>
            <label className="block">
              <span className="mb-1 block text-[11px] text-slate-500 dark:text-slate-400">
                最高租金
              </span>
              <span className="relative block">
                <input
                  inputMode="numeric"
                  placeholder="不限"
                  className="input pr-8 text-right"
                  value={focused === "max" ? draft.max : formatAmount(draft.max)}
                  onFocus={(event) => {
                    setFocused("max");
                    grabCaret(event);
                  }}
                  onBlur={() => setFocused(null)}
                  onChange={(event) =>
                    setDraft((current) => ({
                      ...current,
                      max: digitsOf(event.target.value),
                    }))
                  }
                />
                <span className="pointer-events-none absolute inset-y-0 right-2.5 flex items-center text-xs text-slate-400 dark:text-slate-500">
                  元
                </span>
              </span>
            </label>
          </div>

          {error && (
            <p className="mt-2 text-xs text-rose-600 dark:text-rose-400">
              {error}
            </p>
          )}

          <div className="mt-3 flex items-center justify-between gap-2">
            <button
              type="button"
              className="btn btn-ghost px-3 py-1.5 text-xs"
              onClick={() => pickPreset(null, null)}
            >
              清除條件
            </button>
            <button
              type="button"
              className="btn btn-primary px-3 py-1.5 text-xs"
              disabled={error !== ""}
              onClick={apply}
            >
              套用條件
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

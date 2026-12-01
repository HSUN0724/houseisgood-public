"use client";

import { useId, useRef, useState, type KeyboardEvent } from "react";
import { DISTRICTS_BY_CITY, type HomeCity } from "@/lib/districts-by-city";

/** 選單對齊地點輸入框；先選縣市，再選行政區。 */
export function HomeDistrictPicker({ value, onChange, districts, describedBy }: {
  value: string;
  onChange: (value: string) => void;
  districts: string[];
  describedBy?: string;
}) {
  const listId = useId();
  const input = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [city, setCity] = useState<HomeCity | null>(null);
  const normalize = (text: string) => text.trim().replaceAll("台", "臺");
  const choices = city ? DISTRICTS_BY_CITY[city].filter((district) => !districts.length || districts.includes(district))
    : Object.keys(DISTRICTS_BY_CITY);
  const query = city ? normalize(value).replace(normalize(city), "") : normalize(value);
  const options = choices.filter((option) => normalize(option).includes(query));

  function select(district: string) {
    if (!city && district in DISTRICTS_BY_CITY) {
      setCity(district as HomeCity);
      onChange("");
      setActive(-1);
      setOpen(true);
      input.current?.focus();
      return;
    }
    onChange(district);
    setOpen(false);
    setActive(-1);
    input.current?.focus();
  }

  function keyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Escape") {
      event.preventDefault();
      setOpen(false);
      setActive(-1);
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      setOpen(true);
      if (options.length) setActive((current) => event.key === "ArrowDown"
        ? (current + 1) % options.length
        : (current <= 0 ? options.length : current) - 1);
    } else if (event.key === "Enter" && open && active >= 0 && options[active]) {
      event.preventDefault();
      select(options[active]);
    }
  }

  return (
    <div className="relative flex min-w-0 flex-1 items-center" onBlur={(event) => {
      if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOpen(false);
    }}>
      <input ref={input} id="home-place" role="combobox" aria-autocomplete="list"
        aria-expanded={open} aria-controls={listId} aria-describedby={describedBy}
        aria-activedescendant={open && active >= 0 ? `${listId}-${active}` : undefined}
        value={value} onFocus={() => setOpen(true)} onClick={() => setOpen(true)} onKeyDown={keyDown}
        onChange={(event) => { onChange(event.target.value); setOpen(true); setActive(-1); }}
        placeholder={city ? `請選擇${city}的行政區` : "你想住哪裡？先選台北市／新北市"} autoComplete="off"
        className="h-12 w-full min-w-0 bg-transparent pr-10 font-sans text-base font-semibold text-forest outline-none placeholder:text-forest/45 dark:text-cream dark:placeholder:text-cream/45" />
      <button type="button" aria-label={open ? "收合行政區選單" : "展開行政區選單"}
        aria-expanded={open} aria-controls={listId} className="absolute right-0 top-1/2 -translate-y-1/2 rounded-full p-2 text-forest/70 hover:bg-forest/5 focus-visible:outline-2 focus-visible:outline-forest dark:text-cream"
        onMouseDown={(event) => event.preventDefault()}
        onClick={() => { setOpen(!open); setActive(-1); input.current?.focus(); }}>
        <svg viewBox="0 0 20 20" className={`h-4 w-4 transition-transform ${open ? "rotate-180" : ""}`} fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
          <path d="m5 7 5 5 5-5" />
        </svg>
      </button>
      {open && <div
        className="absolute inset-x-0 top-full z-50 mt-2 max-h-64 w-full overflow-y-auto rounded-2xl border border-forest/10 bg-cream-card p-3 text-left font-sans text-base font-semibold text-forest shadow-xl dark:border-home-night-border dark:bg-home-night-card dark:text-cream">
        <div className="mb-2 flex items-center justify-between gap-2 px-3 text-xs font-bold text-forest/60 dark:text-cream/65">
          <span>{city ? `${city}行政區` : "先選擇縣市"}</span>
          {city && <button type="button" className="rounded-lg px-2 py-1 hover:bg-forest/10 dark:hover:bg-white/10"
            onMouseDown={(event) => event.preventDefault()}
            onClick={() => { setCity(null); onChange(""); setActive(-1); input.current?.focus(); }}>重新選擇縣市</button>}
        </div>
        <div id={listId} role="listbox" aria-label="行政區選項">
        <div role="group" aria-label={city ?? "縣市"}>
          <div className={`grid grid-cols-2 gap-1 ${city ? "sm:grid-cols-3" : ""}`}>
            {options.map((district, index) => <button key={district} id={`${listId}-${index}`} role="option"
              type="button" tabIndex={-1} aria-selected={value === district}
              onMouseDown={(event) => event.preventDefault()} onClick={() => select(district)}
              className={`rounded-xl px-3 py-3 text-left transition-colors hover:bg-forest/10 dark:hover:bg-white/10 ${active === index || value === district ? "bg-forest/10 dark:bg-white/10" : ""}`}>
              {district}
            </button>)}
          </div>
          {!options.length && <p className="px-3 py-4 text-sm text-forest/65 dark:text-cream/65">
            找不到符合的{city ? "行政區" : "縣市"}，請換個關鍵字。
          </p>}
        </div>
        </div>
      </div>}
    </div>
  );
}

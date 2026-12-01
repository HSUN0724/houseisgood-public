"use client";

import { useEffect, useState } from "react";

const COMPARE_KEY = "compare_ids";
const COMPARE_EVENT = "compare-change";

function notify() {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new Event(COMPARE_EVENT));
}

export function getCompareIds(): number[] {
  if (typeof window === "undefined") return [];
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(COMPARE_KEY) ?? "[]");
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function useCompareIds(): number[] {
  const [ids, setIds] = useState<number[]>([]);

  useEffect(() => {
    const sync = () => setIds(getCompareIds());
    sync();

    const onStorage = (event: StorageEvent) => {
      if (event.key && event.key !== COMPARE_KEY) return;
      sync();
    };

    window.addEventListener(COMPARE_EVENT, sync);
    window.addEventListener("storage", onStorage);
    return () => {
      window.removeEventListener(COMPARE_EVENT, sync);
      window.removeEventListener("storage", onStorage);
    };
  }, []);

  return ids;
}

export function toggleCompareId(id: number): number[] {
  const current = getCompareIds();
  const next = current.includes(id)
    ? current.filter((item) => item !== id)
    : [...current, id].slice(-4);
  localStorage.setItem(COMPARE_KEY, JSON.stringify(next));
  notify();
  return next;
}

export function removeCompareId(id: number): number[] {
  const next = getCompareIds().filter((item) => item !== id);
  localStorage.setItem(COMPARE_KEY, JSON.stringify(next));
  notify();
  return next;
}

export function setCompareIds(ids: number[]): void {
  localStorage.setItem(COMPARE_KEY, JSON.stringify(ids.slice(0, 4)));
  notify();
}

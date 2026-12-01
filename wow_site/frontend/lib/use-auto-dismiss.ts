"use client";

import { useEffect } from "react";

/**
 * 值出現後 `ms` 毫秒自動清掉；值換成新的一個就重新計時。
 *
 * `clear` 必須是穩定的函式（`useCallback` 或 setter 包一層），否則每次 render
 * 都會重設計時器，訊息就永遠不會消失。
 *
 * 訊息用「物件 ＋ id」而不是字串，是為了讓「連續兩次相同的訊息」也能重新計時。
 */
export function useAutoDismiss<T>(
  value: T | null | undefined,
  clear: () => void,
  ms = 5000
): void {
  useEffect(() => {
    if (value === null || value === undefined || value === "") return;

    const timer = window.setTimeout(clear, ms);
    return () => window.clearTimeout(timer);
  }, [value, clear, ms]);
}

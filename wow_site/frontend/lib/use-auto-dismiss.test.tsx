import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { useCallback, useState } from "react";

import { useAutoDismiss } from "./use-auto-dismiss";

function useHost(ms: number) {
  const [value, setValue] = useState<{ id: number; text: string } | null>(null);
  const clear = useCallback(() => setValue(null), []);
  useAutoDismiss(value, clear, ms);
  return { value, setValue };
}

describe("useAutoDismiss", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  test("時間到就清掉", () => {
    const { result } = renderHook(() => useHost(3000));

    act(() => result.current.setValue({ id: 1, text: "已排入佇列" }));
    expect(result.current.value).not.toBeNull();

    act(() => {
      vi.advanceTimersByTime(2999);
    });
    expect(result.current.value).not.toBeNull();

    act(() => {
      vi.advanceTimersByTime(1);
    });
    expect(result.current.value).toBeNull();
  });

  test("換成新訊息會重新計時", () => {
    const { result } = renderHook(() => useHost(3000));

    act(() => result.current.setValue({ id: 1, text: "第一則" }));
    act(() => {
      vi.advanceTimersByTime(2000);
    });
    act(() => result.current.setValue({ id: 2, text: "第一則" }));

    act(() => {
      vi.advanceTimersByTime(2000);
    });
    // 第二則才過 2 秒，還不該消失。
    expect(result.current.value?.text).toBe("第一則");

    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(result.current.value).toBeNull();
  });

  test("沒有訊息時不會排程", () => {
    const { result } = renderHook(() => useHost(3000));

    act(() => {
      vi.advanceTimersByTime(10000);
    });
    expect(result.current.value).toBeNull();
  });
});

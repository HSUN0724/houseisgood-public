"use client";

import { useEffect, useSyncExternalStore } from "react";

import {
  getCachedUser,
  loadSession,
  subscribeSession,
} from "@/lib/api";

// 登入狀態存在 HttpOnly cookie，前端只能問後端；掛載後打一次 `/api/me`。
export function useLoggedIn() {
  const user = useSyncExternalStore(
    subscribeSession,
    getCachedUser,
    () => null,
  );

  useEffect(() => {
    void loadSession();
  }, []);

  return Boolean(user);
}

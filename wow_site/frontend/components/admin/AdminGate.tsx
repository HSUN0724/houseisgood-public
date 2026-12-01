"use client";

import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";

import { adminLogout, fetchAdmin, mustChangePassword, type AdminUser } from "@/lib/admin-api";
import { ApiError } from "@/lib/api";
import { AdminProvider } from "@/lib/admin-context";
import {
  ADMIN_CHANGE_PASSWORD_PATH,
  ADMIN_LOGIN_PATH,
  safeNext,
} from "@/lib/admin-path";

/**
 * 進到後台任何一頁之前，先向後端確認登入狀態。
 *
 * 這裡才是真正的守門：proxy 只看 cookie 存不存在，cookie 過期、被撤銷或
 * 帳號被停用時只有 API 知道。確認失敗就帶著目前路徑回登入頁。
 */
export function AdminGate({
  children,
}: {
  children: (admin: AdminUser) => React.ReactNode;
}) {
  const pathname = usePathname();
  const [admin, setAdmin] = useState<AdminUser | null>(null);
  const [error, setError] = useState("");
  // 重試用：讓同一個 pathname 也能重新觸發 effect。
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    setError("");

    fetchAdmin()
      .then((user) => {
        if (!active) return;

        // 新帳號、被重設或被強制變更：先改密碼才能用其他功能。
        if (mustChangePassword(user)) {
          window.location.assign(ADMIN_CHANGE_PASSWORD_PATH);
          return;
        }

        setAdmin(user);
      })
      .catch(async (cause: unknown) => {
        if (!active) return;

        if (cause instanceof ApiError && cause.status === 401) {
          // session 已失效（過期、被撤銷、帳號被改），但 cookie 還在。
          // 不先清 cookie 的話，proxy 會把登入頁又彈回 /admin，形成無限迴圈。
          await adminLogout().catch(() => undefined);
          const next = encodeURIComponent(safeNext(pathname));
          window.location.assign(`${ADMIN_LOGIN_PATH}?next=${next}&expired=1`);
          return;
        }

        // 其他錯誤（例如後端連不上）不要導頁：導頁只會在 proxy 之間來回彈。
        setError((cause as Error).message);
      });

    return () => {
      active = false;
    };
  }, [pathname, attempt]);

  if (admin) {
    return <AdminProvider admin={admin}>{children(admin)}</AdminProvider>;
  }

  if (error) {
    return (
      <div className="flex min-h-dvh flex-col items-center justify-center gap-3 bg-slate-50 px-4 dark:bg-night">
        <p role="alert" className="text-sm text-rose-600 dark:text-rose-400">
          {error}
        </p>
        <button
          type="button"
          className="btn btn-primary"
          onClick={() => setAttempt((value) => value + 1)}
        >
          重試
        </button>
      </div>
    );
  }

  return (
    <div className="flex min-h-dvh items-center justify-center bg-slate-50 px-4 dark:bg-night">
      <p
        className="text-sm text-slate-500 dark:text-slate-400"
        role="status"
        aria-live="polite"
      >
        {"確認登入狀態…"}
      </p>
    </div>
  );
}

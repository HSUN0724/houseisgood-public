"use client";

import type { AdminUser, Permission } from "@/lib/admin-api";
import { hasPermission } from "@/lib/admin-permissions";

/**
 * 頁面層的權限守門：沒有權限時顯示說明，而不是空白或 404。
 *
 * 這只是體驗；API 會自己回 403，前端擋不擋都不影響安全性。
 */
export function RequirePermission({
  admin,
  permission,
  children,
}: {
  admin: AdminUser;
  permission: Permission;
  children: React.ReactNode;
}) {
  if (!hasPermission(admin, permission)) {
    return (
      <div className="card p-6">
        <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
          沒有權限
        </h2>
        <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
          目前的角色（{admin.role}）不能使用這個功能；需要更大權限請找超級管理員。
        </p>
      </div>
    );
  }

  return <>{children}</>;
}

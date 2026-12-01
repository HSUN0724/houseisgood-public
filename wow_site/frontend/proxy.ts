import { NextResponse, type NextRequest } from "next/server";

import { ADMIN_COOKIE_NAME, adminRedirect } from "@/lib/admin-path";

/**
 * 管理後台的頁面導向。
 *
 * 只檢查 cookie **是否存在**：Next 的 proxy 拿不到資料庫，無法驗證 session。
 * 真正的驗證在 `/api/admin/*`，未登入時 API 一律回 401，前端 `AdminGate`
 * 再把人導回登入頁。因此這裡只是提早攔截，避免先看到半個後台畫面。
 */
export function proxy(request: NextRequest) {
  const target = adminRedirect(
    request.nextUrl.pathname,
    request.cookies.has(ADMIN_COOKIE_NAME)
  );

  if (target) {
    return NextResponse.redirect(new URL(target, request.url));
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/admin/:path*"],
};

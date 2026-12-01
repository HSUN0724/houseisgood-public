/**
 * 管理後台的路徑與轉導規則（純函式，方便測試）。
 *
 * `proxy.ts` 只用 cookie 是否**存在**來做頁面導向；真正的身分驗證一律在
 * 後端 API（`/api/admin/*`）。因此這裡的判斷失準只會影響使用者體驗，
 * 不會造成越權。
 */

export const ADMIN_COOKIE_NAME = "wow_admin_session";
export const ADMIN_ROOT = "/admin";
export const ADMIN_LOGIN_PATH = "/admin/login";
export const ADMIN_CHANGE_PASSWORD_PATH = "/admin/change-password";

const ADMIN_PATH = /^\/admin(\/|$|\?)/;

export function isAdminPath(pathname: string): boolean {
  return ADMIN_PATH.test(pathname);
}

/**
 * 算出 proxy 應該導向的位置；回傳 `null` 表示照常render。
 *
 * - 非 `/admin` 路徑：不處理。
 * - 已登入還去登入頁：導回儀表板。
 * - 未登入又要進後台：導到登入頁並記住原本的位置。
 */
export function adminRedirect(
  pathname: string,
  hasSessionCookie: boolean
): string | null {
  if (!isAdminPath(pathname)) return null;

  if (pathname === ADMIN_LOGIN_PATH) {
    return hasSessionCookie ? ADMIN_ROOT : null;
  }

  if (hasSessionCookie) return null;

  return `${ADMIN_LOGIN_PATH}?next=${encodeURIComponent(pathname)}`;
}

/**
 * 只接受後台內部的相對路徑，避免登入後被導到外部網站（open redirect）。
 *
 * 會擋掉 `//evil.com`、`https://…`、`/search`、含反斜線或控制字元的值。
 */
export function safeNext(value: string | null | undefined): string {
  if (!value) return ADMIN_ROOT;

  // 反斜線在部分瀏覽器會被視為斜線，直接拒絕。
  if (value.includes("\\") || /[\u0000-\u001f]/.test(value)) return ADMIN_ROOT;

  // 必須是 /admin 底下的絕對路徑（`//host` 協定相對網址不算）。
  if (!ADMIN_PATH.test(value)) return ADMIN_ROOT;

  return value;
}

import { api } from "@/lib/api";

export type AuditEntry = {
  id: number;
  action: string;
  admin_id: number | null;
  admin_email: string | null;
  target_type: string | null;
  target_id: string | null;
  detail: Record<string, unknown>;
  ip: string | null;
  created_at: string;
};

export type AuditPage = {
  entries: AuditEntry[];
  total: number;
  page: number;
  per_page: number;
  pages: number;
};

/** 稽核動作的中文說明；沒列的照原字顯示。 */
export const AUDIT_ACTION_LABEL: Record<string, string> = {
  "admin.login.success": "登入成功",
  "admin.login.failure": "登入失敗",
  "admin.logout": "登出",
  "admin.password.change": "變更密碼",
  "admin.account.create": "建立帳號",
  "admin.account.role_change": "變更角色",
  "admin.account.disable": "停用帳號",
  "admin.account.enable": "啟用帳號",
  "admin.account.password_reset": "重設密碼",
  "admin.account.force_password_change": "要求變更密碼",
  "admin.job.run": "執行任務",
  "admin.job.cancel": "取消任務",
  "admin.job.schedule": "調整排程",
  "admin.job.definition.create": "新增任務",
  "admin.job.definition.update": "修改任務",
  "admin.job.definition.delete": "刪除任務",
  "admin.landlord.pii_view": "查看房東聯絡資訊",
  "admin.promo.create": "新增輪播圖",
  "admin.promo.update": "修改輪播圖",
  "admin.promo.reorder": "調整輪播順序",
  "admin.promo.delete": "刪除輪播圖",
};

export function actionLabel(action: string): string {
  return AUDIT_ACTION_LABEL[action] ?? action;
}

export type AuditQuery = {
  action?: string;
  admin_id?: number;
  created_from?: string;
  created_to?: string;
  include_login_success?: boolean;
  page?: number;
  per_page?: number;
};

export async function fetchAudit(query: AuditQuery = {}): Promise<AuditPage> {
  const params = new URLSearchParams();
  if (query.action) params.set("action", query.action);
  if (query.admin_id) params.set("admin_id", String(query.admin_id));
  if (query.created_from) params.set("created_from", query.created_from);
  if (query.created_to) params.set("created_to", query.created_to);
  if (query.include_login_success) params.set("include_login_success", "true");
  params.set("page", String(query.page ?? 1));
  params.set("per_page", String(query.per_page ?? 50));

  return api<AuditPage>(`/api/admin/audit?${params.toString()}`);
}

/** 時間（本地）＋秒，稽核需要精確到秒。 */
export function formatAuditTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}/${pad(date.getMonth() + 1)}/${pad(
    date.getDate()
  )} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(
    date.getSeconds()
  )}`;
}

/** `detail` 的顯示文字；空的就回「—」。 */
export function detailText(detail: Record<string, unknown>): string {
  const keys = Object.keys(detail);
  if (keys.length === 0) return "—";
  return JSON.stringify(detail, null, 2);
}

import { api } from "@/lib/api";

/** 管理員帳號（不含密碼雜湊）。 */
export type AdminAccount = {
  id: number;
  email: string;
  display_name: string;
  role: "super_admin" | "operator" | "reviewer";
  status: "A" | "I" | "L";
  must_change_password: boolean;
  password_expires_at: string | null;
  last_login_at: string | null;
  created_at: string;
};

export type AdminAccountWithPassword = {
  admin: AdminAccount;
  /** 只回這一次；沒抄下來就只能再重設。 */
  initial_password: string;
};

export async function fetchAdmins(): Promise<AdminAccount[]> {
  const data = await api<{ admins: AdminAccount[] }>("/api/admin/admins");
  return data.admins;
}

/** 建立管理員：密碼由後端產生，回傳的一次性密碼只顯示一次。 */
export async function createAdmin(input: {
  email: string;
  display_name: string;
  role: AdminAccount["role"];
}): Promise<AdminAccountWithPassword> {
  return api<AdminAccountWithPassword>("/api/admin/admins", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export async function updateAdmin(
  adminId: number,
  input: { role?: AdminAccount["role"]; enabled?: boolean }
): Promise<AdminAccount> {
  return api<AdminAccount>(`/api/admin/admins/${adminId}`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export async function resetAdminPassword(
  adminId: number
): Promise<AdminAccountWithPassword> {
  return api<AdminAccountWithPassword>(
    `/api/admin/admins/${adminId}/reset-password`,
    { method: "POST" }
  );
}

/** 要求該帳號下次登入先改密碼（不換密碼）。 */
export async function forcePasswordChange(
  adminId: number
): Promise<AdminAccount> {
  return api<AdminAccount>(
    `/api/admin/admins/${adminId}/force-password-change`,
    { method: "POST" }
  );
}

export const ACCOUNT_STATUS_LABEL: Record<AdminAccount["status"], string> = {
  A: "啟用",
  I: "停用",
  L: "鎖定中",
};

export const ROLE_OPTIONS: { value: AdminAccount["role"]; label: string }[] = [
  { value: "super_admin", label: "超級管理員" },
  { value: "operator", label: "營運人員" },
  { value: "reviewer", label: "審核人員" },
];

/** 「待變更密碼」或「密碼已過期」的提示文字；不需要時回 null。 */
export function passwordHint(admin: AdminAccount, now = new Date()): string | null {
  if (admin.must_change_password) return "待變更密碼";
  if (!admin.password_expires_at) return null;
  const expires = new Date(admin.password_expires_at);
  if (Number.isNaN(expires.getTime())) return null;
  if (expires <= now) return "密碼已過期";
  const days = Math.ceil((expires.getTime() - now.getTime()) / 86_400_000);
  return days <= 14 ? `${days} 天後過期` : null;
}

/** 最後登入時間；從未登入時回「從未」。 */
export function lastLoginLabel(iso: string | null): string {
  if (!iso) return "從未";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "從未";
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}/${pad(date.getMonth() + 1)}/${pad(
    date.getDate()
  )} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

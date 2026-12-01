import { api } from "@/lib/api";

export type AdminRole = "super_admin" | "operator" | "reviewer";

export type Permission =
  | "dashboard:view"
  | "job:view"
  | "job:run"
  | "landlord:view"
  | "landlord:review"
  | "landlord:pii"
  | "promo:manage"
  | "admin:manage"
  | "audit:view";

export type AdminUser = {
  id: number;
  email: string;
  display_name: string;
  role: AdminRole;
  permissions: Permission[];
  /** 新帳號、被重設或被強制變更：登入後只能改密碼。 */
  must_change_password?: boolean;
  /** 密碼已過期（同樣只能改密碼）。 */
  password_expired?: boolean;
};

type LoginResponse = {
  success: boolean;
  message: string;
  admin: AdminUser;
};

/** 登入；成功後後端會設定 HttpOnly 的 wow_admin_session。 */
export async function adminLogin(
  email: string,
  password: string
): Promise<AdminUser> {
  const data = await api<LoginResponse>("/api/admin/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  return data.admin;
}

/** 登出；即使原本就沒有登入，後端也回成功。 */
export async function adminLogout(): Promise<void> {
  await api<{ success: boolean }>("/api/admin/auth/logout", {
    method: "POST",
  });
}

/** 取得目前登入的管理員；未登入時會丟出錯誤。 */
export async function fetchAdmin(): Promise<AdminUser> {
  const data = await api<{ admin: AdminUser }>("/api/admin/auth/me");
  return data.admin;
}


/** 自己變更密碼；成功後「必須變更」的旗標會被清掉。 */
export async function changePassword(
  currentPassword: string,
  newPassword: string
): Promise<void> {
  await api<{ success: boolean }>("/api/admin/auth/change-password", {
    method: "POST",
    body: JSON.stringify({
      current_password: currentPassword,
      new_password: newPassword,
    }),
  });
}

/** 是否必須先改密碼（新帳號、被重設、被強制變更或已過期）。 */
export function mustChangePassword(admin: AdminUser | null | undefined): boolean {
  return Boolean(admin?.must_change_password || admin?.password_expired);
}

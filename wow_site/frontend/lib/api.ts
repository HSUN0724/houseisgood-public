export const NETWORK_ERROR =
  "無法連線到後端，請確認 API 已啟動且網路可達";

/** API 回應不是 2xx 時的錯誤；`status` 讓呼叫端分辨 401 與其他失敗。 */
export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

/**
 * 一律使用相對路徑：`next.config.mjs` 會把 `/api/*` 代理到後端，
 * 瀏覽器端因此是同源請求，HttpOnly 的 `wow_session` cookie 才會自動帶上。
 */
function apiBase(): string {
  return process.env.NEXT_PUBLIC_API_URL ?? "";
}

export const API = apiBase();

export type SessionUser = {
  id: number;
  nickname: string;
  email: string;
  is_landlord?: boolean;
};

// 登入狀態快取：`loadSession()` 打一次 `/api/me`，其餘元件同步讀取，
// 避免每個按鈕都各自打一次 API。
let cachedUser: SessionUser | null | undefined;

const sessionListeners = new Set<() => void>();

function emitSession(): void {
  for (const listener of sessionListeners) listener();
}

// 讓 Nav 等長壽命元件在登入／登出後立即更新，不必重新整理。
export function subscribeSession(listener: () => void): () => void {
  sessionListeners.add(listener);
  return () => {
    sessionListeners.delete(listener);
  };
}

export async function loadSession(): Promise<SessionUser | null> {
  try {
    const data = await api<{ user: SessionUser }>("/api/me");
    cachedUser = data.user;
  } catch {
    cachedUser = null;
  }
  emitSession();
  return cachedUser ?? null;
}

export function getCachedUser(): SessionUser | null {
  return cachedUser ?? null;
}

export function clearSessionCache(): void {
  cachedUser = undefined;
  emitSession();
}

export function formatApiError(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail.map((item) => {
      if (typeof item === "string") return item;
      if (item && typeof item === "object") {
        const value = item as { msg?: unknown; loc?: unknown };
        const field = Array.isArray(value.loc)
          ? value.loc.filter((part) => part !== "body").join(".")
          : "";
        const message =
          typeof value.msg === "string" ? value.msg : JSON.stringify(item);
        return field ? `${field}：${message}` : message;
      }
      return String(item);
    });
    return messages.join("；") || "請求失敗";
  }
  if (detail && typeof detail === "object") return JSON.stringify(detail);
  return "請求失敗";
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    ...(init.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
    ...((init.headers as Record<string, string>) ?? {}),
  };

  let response: Response;
  try {
    response = await fetch(`${API}${path}`, {
      ...init,
      headers,
      credentials: "same-origin",
    });
  } catch {
    throw new Error(NETWORK_ERROR);
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(formatApiError(data?.detail), response.status);
  }
  return data as T;
}

export async function apiStream<T>(
  path: string,
  init: RequestInit,
  onEvent: (event: T) => void,
): Promise<void> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...((init.headers as Record<string, string>) ?? {}),
  };

  let response: Response;
  try {
    response = await fetch(`${API}${path}`, {
      ...init,
      headers,
      credentials: "same-origin",
    });
  } catch {
    throw new Error(NETWORK_ERROR);
  }
  if (!response.ok || !response.body) {
    const data = await response.json().catch(() => null);
    throw new Error(formatApiError(data?.detail));
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const chunks = buffer.split("\n\n");
      buffer = chunks.pop() ?? "";
      for (const chunk of chunks) {
        const line = chunk.split("\n").find((row) => row.startsWith("data:"));
        if (line) onEvent(JSON.parse(line.slice(5).trim()) as T);
      }
    }
  } finally {
    await reader.cancel().catch(() => undefined);
  }
}

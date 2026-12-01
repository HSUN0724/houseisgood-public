import { api } from "@/lib/api";

/**
 * 搜尋頁的推廣輪播。
 *
 * 名稱刻意避開 `ad` / `banner`：廣告阻擋外掛會依 class 或網址把這類元素藏起來。
 */
export type PromoSlide = {
  id: number;
  /** 可為空字串；畫面上請用 `promoLabel()`。 */
  title: string;
  /** 沒有圖（只填網址且抓不到分享圖）時為 null，改顯示文字卡片。 */
  image_url: string | null;
  description: string | null;
  link_url: string | null;
};

export type PromoAdminSlide = PromoSlide & {
  sort_order: number;
  enabled: boolean;
  starts_at: string | null;
  ends_at: string | null;
  created_at: string;
  updated_at: string;
};

export type PromoInput = {
  title: string;
  description: string | null;
  link_url: string | null;
  enabled: boolean;
  starts_at: string | null;
  ends_at: string | null;
};

/** 每幾毫秒換下一張。 */
export const PROMO_INTERVAL_MS = 5000;
export const PROMO_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];
export const PROMO_MAX_IMAGE_BYTES = 5 * 1024 * 1024;

export async function fetchPromos(): Promise<PromoSlide[]> {
  const data = await api<{ slides: PromoSlide[] }>("/api/promos");
  return data.slides;
}

export async function fetchAdminPromos(): Promise<PromoAdminSlide[]> {
  const data = await api<{ slides: PromoAdminSlide[] }>("/api/admin/promos");
  return data.slides;
}

/**
 * 新增輪播。沒給圖片時，後端會抓 `link_url`（必須是外部網址）的分享圖與標題，
 * 抓不到圖就存成文字卡片。
 */
export async function createPromo(
  input: PromoInput,
  image: File | null
): Promise<PromoAdminSlide> {
  const body = new FormData();
  body.append("payload", JSON.stringify(input));
  if (image) body.append("image", image);
  return api<PromoAdminSlide>("/api/admin/promos", { method: "POST", body });
}

export async function updatePromo(
  promoId: number,
  input: Partial<PromoInput>
): Promise<PromoAdminSlide> {
  return api<PromoAdminSlide>(`/api/admin/promos/${promoId}`, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export async function movePromo(
  promoId: number,
  direction: "up" | "down"
): Promise<PromoAdminSlide[]> {
  const data = await api<{ slides: PromoAdminSlide[] }>(
    `/api/admin/promos/${promoId}/move`,
    { method: "POST", body: JSON.stringify({ direction }) }
  );
  return data.slides;
}

export async function deletePromo(promoId: number): Promise<void> {
  // 204 沒有內容，api() 解析 JSON 失敗會回 null，不影響。
  await api<null>(`/api/admin/promos/${promoId}`, { method: "DELETE" });
}

export function isExternalLink(url: string | null | undefined): boolean {
  return Boolean(url && /^https?:\/\//.test(url.trim()));
}

/** 卡片上顯示的網域，例如 `partner.example`；不是外部網址時回 null。 */
export function linkHost(url: string | null): string | null {
  if (!isExternalLink(url)) return null;
  try {
    return new URL(url!).hostname.replace(/^www\./, "");
  } catch {
    return null;
  }
}

/**
 * 輪播的名稱：沒填標題時用網域，再沒有就叫「推薦活動」。
 *
 * 圖片的替代文字、圓點按鈕與後台列表都用它——圖片是連結，沒有文字的話
 * 讀螢幕軟體的使用者不知道點下去會去哪裡。
 */
export function promoLabel(slide: Pick<PromoSlide, "title" | "link_url">): string {
  return slide.title.trim() || linkHost(slide.link_url) || "推薦活動";
}

/** 刊登期間的狀態，給後台列表顯示。 */
export function promoStatus(
  slide: Pick<PromoAdminSlide, "enabled" | "starts_at" | "ends_at">,
  now = new Date()
): "停用" | "尚未開始" | "已結束" | "刊登中" {
  if (!slide.enabled) return "停用";
  if (slide.starts_at && new Date(slide.starts_at) > now) return "尚未開始";
  if (slide.ends_at && new Date(slide.ends_at) <= now) return "已結束";
  return "刊登中";
}

/** `datetime-local` 輸入框的值（本地時間、到分鐘）↔ ISO 字串。 */
export function toLocalInput(iso: string | null): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(
    date.getHours()
  )}:${pad(date.getMinutes())}`;
}

export function fromLocalInput(value: string): string | null {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date.toISOString();
}

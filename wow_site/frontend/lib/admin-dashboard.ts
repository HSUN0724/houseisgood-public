import { api } from "@/lib/api";

/**
 * 管理後台儀表板的型別與純函式。
 *
 * 判斷「幾小時算過期」的是後端（`backend/services/admin_dashboard_service.py`），
 * 前端只負責把 `status` 轉成顏色與文字，不重算門檻，兩邊才不會各有一套規則。
 */

export type FreshnessStatus = "ok" | "warn" | "stale";

export type DashboardListings = {
  total: number;
  active: number;
  new_today: number;
  delisted_today: number;
  new_7d: number;
};

export type FreshnessItem = {
  key: string;
  label: string;
  last_at: string | null;
  age_hours: number | null;
  warn_hours: number;
  stale_hours: number;
  status: FreshnessStatus;
};

export type QualityItem = {
  key: string;
  label: string;
  count: number;
};

export type DashboardMembers = {
  users: number;
  users_today: number;
  active_7d: number;
  sessions: number;
  favorites: number;
  conversations: number;
};

export type DashboardLandlord = {
  by_status: Record<string, number>;
};

export type DashboardSystem = {
  db_size_bytes: number;
  alembic_current: string | null;
  alembic_head: string | null;
  alembic_in_sync: boolean;
  app_version: string;
  environment: string;
};

export type TrendPoint = { date: string; count: number };

export type AdminTrends = {
  generated_at: string;
  days: number;
  new_listings: TrendPoint[];
  delisted: TrendPoint[];
  new_users: TrendPoint[];
  logins: TrendPoint[];
};

export type AdminDashboardData = {
  generated_at: string;
  listings: DashboardListings;
  freshness: FreshnessItem[];
  quality: QualityItem[];
  members: DashboardMembers;
  landlord: DashboardLandlord;
  system: DashboardSystem;
};

/** 取得整頁的統計；後端一次查完，前端不必分五次請求。 */
export async function fetchDashboard(): Promise<AdminDashboardData> {
  return api<AdminDashboardData>("/api/admin/dashboard");
}

/** 近 N 天的每日趨勢（後端以台北時間分日、缺的補 0）。 */
export async function fetchTrends(days: number): Promise<AdminTrends> {
  return api<AdminTrends>(`/api/admin/dashboard/trends?days=${days}`);
}

/** 折線圖的座標字串；`max` 為 0 時回一條貼齊底部的線。 */
export function polylinePoints(
  values: number[],
  max: number,
  width = 600,
  height = 120
): string {
  if (values.length === 0) return "";
  if (values.length === 1) {
    return `0,${height / 2} ${width},${height / 2}`;
  }

  const scale = max > 0 ? max : 1;
  return values
    .map((value, index) => {
      const x = (index / (values.length - 1)) * width;
      const y = height - (value / scale) * height;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}

/** 序列的合計與單日最大值，給圖表標示用。 */
export function trendStats(values: number[]): { total: number; max: number } {
  return values.reduce(
    (acc, value) => ({
      total: acc.total + value,
      max: Math.max(acc.max, value),
    }),
    { total: 0, max: 0 }
  );
}

/**
 * 資料新鮮度狀態對應的文字與樣式。
 *
 * 狀態一律用**文字＋顏色**表達（不只靠顏色），所以這裡沒有圓點之類的純顏色
 * 標記。`badge` 的 class 只出現在這個檔案，Tailwind 的 content 一定要涵蓋
 * `lib/`（見 `tailwind.config.ts`），否則深色模式的樣式會被 purge。
 */
export const FRESHNESS_TONE: Record<
  FreshnessStatus,
  { label: string; badge: string }
> = {
  ok: {
    label: "正常",
    badge:
      "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300",
  },
  warn: {
    label: "注意",
    badge: "bg-amber-50 text-amber-800 dark:bg-amber-500/10 dark:text-amber-300",
  },
  stale: {
    label: "過期",
    badge: "bg-rose-50 text-rose-700 dark:bg-rose-500/10 dark:text-rose-300",
  },
};

/** `wow.landlord_listing` 的狀態值（資料庫 CHECK 約束的三個值）。 */
const LANDLORD_STATUS_LABEL: Record<string, string> = {
  unpublished: "未發布",
  published: "已發布",
  withdrawn: "已撤回",
};

export function landlordStatusLabel(status: string): string {
  return LANDLORD_STATUS_LABEL[status] ?? status;
}

/** 相對時間，例如「40 小時前」；`null` 代表這個流程從未執行。 */
export function relativeTime(iso: string | null, now: Date = new Date()): string {
  if (!iso) return "從未執行";
  const target = new Date(iso).getTime();
  if (Number.isNaN(target)) return "—";

  const minutes = Math.floor((now.getTime() - target) / 60_000);
  // 伺服器時鐘比瀏覽器快一點時會出現負值，當成「剛剛」而不是「−1 分鐘前」。
  if (minutes < 1) return "剛剛";
  if (minutes < 60) return `${minutes} 分鐘前`;

  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} 小時前`;

  return `${Math.floor(hours / 24)} 天前`;
}

/** 絕對時間（本地時區），例如「11/01 10:16」。 */
export function formatTimestamp(iso: string | null): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${pad(date.getMonth() + 1)}/${pad(date.getDate())} ${pad(
    date.getHours()
  )}:${pad(date.getMinutes())}`;
}

/** 百分比；分母為 0 時回「—」，不要顯示 `NaN%`。 */
export function percent(count: number, total: number): string {
  if (!Number.isFinite(total) || total <= 0) return "—";
  return `${((count / total) * 100).toFixed(1)}%`;
}

const BYTE_UNITS = ["B", "KB", "MB", "GB", "TB"];

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "—";

  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < BYTE_UNITS.length - 1) {
    value /= 1024;
    unit += 1;
  }
  // 三位數以上不顯示小數（「278 MB」比「278.0 MB」好讀）。
  const digits = unit === 0 || value >= 100 ? 0 : 1;
  return `${value.toFixed(digits)} ${BYTE_UNITS[unit]}`;
}

/** 需要立刻處理的項目：只有紅燈。黃燈留在清單裡自己看，不跳橫幅。 */
export function staleAlerts(items: FreshnessItem[]): FreshnessItem[] {
  return items.filter((item) => item.status === "stale");
}

export type ThresholdGroup = {
  warn_hours: number;
  stale_hours: number;
  labels: string[];
};

/**
 * 依門檻把項目分組，供清單下方的小字使用。
 *
 * 分組是從實際回應算出來的，不是寫死的清單——之後新增或調整門檻，
 * 小字會自己跟著變，不會出現「畫面寫 36 小時、程式其實是 48」的情況。
 * 順序照項目在回應中的順序。
 */
export function thresholdGroups(items: FreshnessItem[]): ThresholdGroup[] {
  const groups = new Map<string, ThresholdGroup>();

  for (const item of items) {
    const key = `${item.warn_hours}/${item.stale_hours}`;
    const group = groups.get(key);
    if (group) {
      group.labels.push(item.label);
    } else {
      groups.set(key, {
        warn_hours: item.warn_hours,
        stale_hours: item.stale_hours,
        labels: [item.label],
      });
    }
  }

  return [...groups.values()];
}

/** 小字的一行，例如「24／36 小時：591 列表掃描、家具推論」。 */
export function thresholdHint(group: ThresholdGroup): string {
  return `${group.warn_hours}／${group.stale_hours} 小時：${group.labels.join("、")}`;
}

/** 逗號分隔的整數，例如 11847 → "11,847"。 */
export function formatNumber(value: number): string {
  if (!Number.isFinite(value)) return "—";
  return value.toLocaleString("zh-TW");
}

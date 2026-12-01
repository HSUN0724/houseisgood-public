import { api } from "@/lib/api";

/**
 * 後台批次任務的型別與純函式。
 *
 * 這裡只做「把狀態變成文字與顏色」；能不能取消、什麼時候會被逾時，都是後端
 * 決定的（`backend/jobs/catalog.py` 與 `backend/jobs/runner.py`）。
 */

export type JobStatus =
  | "pending"
  | "running"
  | "succeeded"
  | "failed"
  | "cancelled";

/** `interval`：每隔 N 分鐘；`calendar`：指定月／日／時／分。 */
export type ScheduleKind = "interval" | "calendar";

export type Recurrence = {
  months: number[];
  days: number[];
  hours: number[];
  minutes: number[];
};

export type JobSchedule = {
  enabled: boolean;
  kind: ScheduleKind;
  every_minutes: number | null;
  recurrence: Recurrence | null;
  next_run_at: string | null;
  last_enqueued_at: string | null;
};

export type JobEdge = {
  key: number;
  condition: "success" | "failure" | "always";
};

export type JobRun = {
  id: number;
  key: number;
  label: string;
  status: JobStatus;
  runner: string;
  requested_at: string;
  started_at: string | null;
  finished_at: string | null;
  duration_seconds: number | null;
  exit_code: number | null;
  message: string | null;
  worker_id: string | null;
  /** 這次執行實際使用的參數（排入時的快照）。 */
  params?: Record<string, unknown>;
  /** 由哪一筆任務接續觸發。 */
  triggered_by_job_id?: number | null;
  chain_depth?: number;
  cancel_requested: boolean;
  /** 失敗通知的寄送結果；沒寄（沒有收件人／冷卻中）時都是 null。 */
  alert_sent_at: string | null;
  alert_error: string | null;
  known: boolean;
};

export type JobDetail = JobRun & { log_tail: string | null };

export type JobDefinition = {
  key: number;
  label: string;
  description: string;
  //: `scripts/` 裡的模組路徑（建立後不可改）。
  script: string;
  /** 參數值；欄位與型別由腳本表頭決定。 */
  params: Record<string, unknown>;
  /** 表頭與資料庫不一致時的說明；有值就不能執行。 */
  params_error: string | null;
  /** 實際會執行的指令（畫面預覽用）。 */
  command: string;
  /** 前置任務（最多一個）；null = 只能手動或排程觸發。 */
  trigger: JobEdge | null;
  runner: string;
  estimated_seconds: number;
  timeout_seconds: number;
  cancellable: boolean;
  danger: boolean;
  enabled: boolean;
  /** 覆寫通知冷卻分鐘數；null = 跟隨全域。 */
  alert_cooldown_minutes: number | null;
  schedule: JobSchedule;
  last_job: JobRun | null;
  /** 失敗通知收件人（每個任務各自一份）。 */
  notifications: JobNotification[];
};

export type JobNotification = { email: string; enabled: boolean };

export type JobWorker = {
  worker_id: string;
  runner: string;
  hostname: string;
  pid: number | null;
  started_at: string;
  last_seen_at: string;
  online: boolean;
  seconds_since_seen: number;
};

export type JobsOverview = {
  generated_at: string;
  jobs: JobDefinition[];
  recent: JobRun[];
  workers: JobWorker[];
  offline_seconds: number;
  smtp_configured: boolean;
  alert_cooldown_minutes: number;
};

/** 任務目錄＋排程＋最近紀錄＋worker 心跳。 */
export async function fetchJobs(): Promise<JobsOverview> {
  return api<JobsOverview>("/api/admin/jobs");
}

/** 單筆任務的輸出尾端（清單不含 log，避免一次傳太多）。 */
export async function fetchJobDetail(jobId: number): Promise<JobDetail> {
  return api<JobDetail>(`/api/admin/jobs/${jobId}`);
}

export async function runJob(
  key: number,
  params?: Record<string, unknown>
): Promise<{ message: string; job: JobRun }> {
  return api<{ message: string; job: JobRun }>(
    `/api/admin/jobs/${key}/run`,
    { method: "POST", body: JSON.stringify(params ? { params } : {}) }
  );
}

/** 設定或清除前置任務（`null` = 沒有前置）。 */
export async function setDefinitionTrigger(
  key: number,
  trigger: JobEdge | null
): Promise<JobDefinition> {
  return api<JobDefinition>(
    `/api/admin/jobs/definitions/${key}/trigger`,
    {
      method: "PUT",
      body: JSON.stringify({
        key: trigger?.key ?? null,
        condition: trigger?.condition ?? "success",
      }),
    }
  );
}

export async function cancelJob(
  jobId: number
): Promise<{ message: string; job: JobRun }> {
  return api<{ message: string; job: JobRun }>(
    `/api/admin/jobs/${jobId}/cancel`,
    { method: "POST" }
  );
}

export async function updateSchedule(
  key: number,
  input: {
    enabled: boolean;
    kind: ScheduleKind;
    every_minutes?: number | null;
    recurrence?: Recurrence | null;
  }
): Promise<JobDefinition> {
  return api<JobDefinition>(
    `/api/admin/jobs/schedules/${key}`,
    { method: "PATCH", body: JSON.stringify(input) }
  );
}

export type SchedulePreview = {
  next_runs: string[];
  warning: string | null;
};

/** 存檔前算「接下來幾次」，規則在後端（`backend/jobs/schedule.py`）。 */
export async function previewSchedule(input: {
  kind: ScheduleKind;
  every_minutes?: number | null;
  recurrence?: Recurrence | null;
  count?: number;
}): Promise<SchedulePreview> {
  return api<SchedulePreview>("/api/admin/jobs/schedule-preview", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

/** 腳本表頭宣告的一個參數；後台表單照這個 schema 產生。 */
export type BatchParam = {
  name: string;
  label: string;
  type: "str" | "int" | "float" | "bool" | "choice";
  default: unknown;
  required: boolean;
  min: number | null;
  max: number | null;
  choices: string[];
  help: string;
};

/** `scripts/` 底下一個帶表頭的批次。 */
export type BatchInfo = {
  module: string;
  label: string;
  summary: string;
  runner: string;
  timeout_seconds: number;
  estimated_seconds: number;
  default_every_minutes: number;
  danger: boolean;
  params: BatchParam[];
};

export type BatchProblem = { path: string; message: string };

export async function fetchBatches(): Promise<{
  batches: BatchInfo[];
  problems: BatchProblem[];
}> {
  return api<{ batches: BatchInfo[]; problems: BatchProblem[] }>(
    "/api/admin/jobs/batches"
  );
}

export type DefinitionInput = {
  script: string;
  params: Record<string, unknown>;
  label: string;
  description?: string;
  estimated_seconds?: number;
  timeout_seconds?: number;
  default_every_minutes?: number;
};

/** 新增任務；模組必須在 `scripts/` 內且有表頭（API 會再驗一次）。 */
export async function createDefinition(
  input: DefinitionInput
): Promise<JobDefinition> {
  return api<JobDefinition>("/api/admin/jobs/definitions", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

/** 調整名稱、說明、逾時、預設間隔與啟停（腳本不可改）。 */
export async function updateDefinition(
  key: number,
  input: {
    params?: Record<string, unknown>;
    label?: string;
    description?: string;
    timeout_seconds?: number;
    default_every_minutes?: number;
    enabled?: boolean;
  }
): Promise<JobDefinition> {
  return api<JobDefinition>(
    `/api/admin/jobs/definitions/${key}`,
    { method: "PATCH", body: JSON.stringify(input) }
  );
}

/** 新增失敗通知收件人（每個任務各自一份）。 */
export async function addJobNotification(
  key: number,
  email: string
): Promise<JobDefinition> {
  return api<JobDefinition>(
    `/api/admin/jobs/definitions/${key}/notifications`,
    { method: "POST", body: JSON.stringify({ email }) }
  );
}

export async function setJobNotificationEnabled(
  key: number,
  email: string,
  enabled: boolean
): Promise<JobDefinition> {
  return api<JobDefinition>(
    `/api/admin/jobs/definitions/${key}/notifications/${encodeURIComponent(email)}`,
    { method: "PATCH", body: JSON.stringify({ enabled }) }
  );
}

export async function removeJobNotification(
  key: number,
  email: string
): Promise<JobDefinition> {
  return api<JobDefinition>(
    `/api/admin/jobs/definitions/${key}/notifications/${encodeURIComponent(email)}`,
    { method: "DELETE" }
  );
}

/** 設定這個任務的通知冷卻分鐘數（null = 跟隨全域）。 */
export async function updateNotificationSettings(
  key: number,
  alertCooldownMinutes: number | null
): Promise<JobDefinition> {
  return api<JobDefinition>(
    `/api/admin/jobs/definitions/${key}/notifications`,
    {
      method: "PATCH",
      body: JSON.stringify({ alert_cooldown_minutes: alertCooldownMinutes }),
    }
  );
}

/** 寄一封測試信到清單上的某個信箱（不經過任務執行、不受冷卻影響）。 */
export async function testJobNotification(
  key: number,
  email: string
): Promise<{ message: string }> {
  return api<{ message: string }>(
    `/api/admin/jobs/definitions/${key}/notifications/test`,
    { method: "POST", body: JSON.stringify({ email }) }
  );
}

/** 刪除任務定義（排程一併刪除，歷史執行紀錄保留）。 */
export async function deleteDefinition(key: number): Promise<void> {
  await api<{ success: boolean }>(
    `/api/admin/jobs/definitions/${key}`,
    { method: "DELETE" }
  );
}

export const JOB_STATUS_TONE: Record<
  JobStatus,
  { label: string; badge: string; dot: string }
> = {
  pending: {
    label: "排隊中",
    badge: "bg-amber-50 text-amber-800 dark:bg-amber-500/10 dark:text-amber-300",
    dot: "bg-amber-500",
  },
  running: {
    label: "執行中",
    badge: "bg-sky-50 text-sky-800 dark:bg-sky-500/10 dark:text-sky-300",
    dot: "bg-sky-500",
  },
  succeeded: {
    label: "成功",
    badge:
      "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300",
    dot: "bg-emerald-500",
  },
  failed: {
    label: "失敗",
    badge: "bg-rose-50 text-rose-700 dark:bg-rose-500/10 dark:text-rose-300",
    dot: "bg-rose-500",
  },
  cancelled: {
    label: "已取消",
    badge: "bg-slate-100 text-slate-600 dark:bg-white/10 dark:text-slate-300",
    dot: "bg-slate-400",
  },
};

/** 還在跑（或排隊）的任務：只有這種情況才需要輪詢。 */
export function isActiveStatus(status: JobStatus): boolean {
  return status === "pending" || status === "running";
}

export function hasActiveRun(runs: JobRun[]): boolean {
  return runs.some((run) => isActiveStatus(run.status));
}

/** 秒數 → 人看的文字；`null` 代表還沒跑完或沒開始。 */
export function formatDuration(seconds: number | null): string {
  if (seconds === null || !Number.isFinite(seconds) || seconds < 0) return "—";
  if (seconds < 10) return `${seconds.toFixed(1)} 秒`;
  if (seconds < 60) return `${Math.round(seconds)} 秒`;

  const minutes = Math.floor(seconds / 60);
  const rest = Math.round(seconds % 60);
  return rest === 0 ? `${minutes} 分` : `${minutes} 分 ${rest} 秒`;
}

/** 「5 秒前」／「3 分鐘前」。 */
export function formatAgo(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 1) return "剛剛";
  if (seconds < 60) return `${Math.round(seconds)} 秒前`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)} 分鐘前`;
  return `${Math.floor(seconds / 3600)} 小時前`;
}

/** 排程的一句話說明。 */
export function scheduleSummary(schedule: JobSchedule): string {
  if (!schedule.enabled) return "停用";
  if (schedule.kind === "calendar" && schedule.recurrence) {
    return describeRecurrence(schedule.recurrence);
  }
  if (schedule.every_minutes === null) return "停用";
  return `每 ${schedule.every_minutes} 分鐘`;
}

const MAX_LISTED_TIMES = 3;

/** 把「月／日／時／分」翻成一句話，例如「每月 1 日 03:00」。 */
export function describeRecurrence(recurrence: Recurrence): string {
  const months = [...recurrence.months].sort((a, b) => a - b);
  const days = [...recurrence.days].sort((a, b) => a - b);

  let datePart: string;
  if (months.length === 0 && days.length === 0) {
    datePart = "每天";
  } else if (months.length === 0) {
    datePart = `每月 ${days.join("、")} 日`;
  } else if (days.length === 0) {
    datePart = `每年 ${months.join("、")} 月每天`;
  } else {
    datePart = `每年 ${months.join("、")} 月 ${days.join("、")} 日`;
  }

  return `${datePart} ${describeTimes(recurrence)}`;
}

function describeTimes(recurrence: Recurrence): string {
  const times: string[] = [];
  for (const hour of [...recurrence.hours].sort((a, b) => a - b)) {
    for (const minute of [...recurrence.minutes].sort((a, b) => a - b)) {
      times.push(
        `${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}`
      );
    }
  }

  if (times.length === 0) return "（未選時間）";
  if (times.length <= MAX_LISTED_TIMES) return times.join("、");
  return `${times.slice(0, MAX_LISTED_TIMES).join("、")} 等 ${times.length} 個時間`;
}

/** chips 的切換：有就移除，沒有就加入（保持排序）。 */
export function toggleNumber(values: number[], value: number): number[] {
  return values.includes(value)
    ? values.filter((item) => item !== value)
    : [...values, value].sort((left, right) => left - right);
}

/** 本地時區的 HH:mm。 */
export function formatClock(iso: string | null): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

/**
 * worker 的狀態說明。
 *
 * 沒有 online 的 worker 時要講清楚「按了也不會跑」——否則使用者會以為
 * 任務卡住是程式的問題。
 */
export function workerSummary(workers: JobWorker[]): {
  online: boolean;
  text: string;
} {
  const online = workers.filter((worker) => worker.online);
  if (online.length === 0) {
    // 這句要講清楚「按了不會跑」，否則使用者會以為任務卡住。
    return {
      online: false,
      text: "沒有 worker 在線：任務會排隊，但不會執行",
    };
  }
  // 主機名稱與心跳秒數對營運沒有幫助，畫面只留「上線中」。
  return { online: true, text: "worker 上線中" };
}


/**
 * 目前有哪些 runner 有在線的 worker。
 *
 * 「執行」按鈕要靠它決定能不能按：沒有 worker 時按了也只是排隊，
 * 使用者會以為任務已經開始跑（後端也會回 409）。
 */
export function onlineRunners(workers: JobWorker[]): Set<string> {
  return new Set(
    workers.filter((worker) => worker.online).map((worker) => worker.runner)
  );
}


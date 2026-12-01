"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { JobDefinitionForm, type DefinitionFormValues } from "@/components/admin/JobDefinitionForm";
import { RunJobDialog } from "@/components/admin/RunJobDialog";
import { JobHistory } from "@/components/admin/JobHistory";
import { JobTable } from "@/components/admin/JobTable";
import type { SchedulePayload } from "@/components/admin/ScheduleEditor";
import {
  cancelJob,
  addJobNotification,
  createDefinition,
  deleteDefinition,
  fetchJobDetail,
  fetchJobs,
  fetchBatches,
  formatClock,
  hasActiveRun,
  isActiveStatus,
  onlineRunners,
  removeJobNotification,
  runJob,
  setDefinitionTrigger,
  setJobNotificationEnabled,
  testJobNotification,
  updateNotificationSettings,
  updateDefinition,
  updateSchedule,
  workerSummary,
  type JobDefinition,
  type JobDetail,
  type JobsOverview,
  type BatchInfo,
} from "@/lib/admin-jobs";
import { useAdmin } from "@/lib/admin-context";
import { hasPermission } from "@/lib/admin-permissions";
import { useAutoDismiss } from "@/lib/use-auto-dismiss";

type DefinitionFormState =
  | { mode: "create" }
  | { mode: "edit"; definition: JobDefinition };

/**
 * 批次任務頁。
 *
 * 這一頁只排隊、取消與設定排程，真正執行的是 worker。因此：
 * - 有任務在排隊／執行時每 3 秒更新一次，其他時間不輪詢；
 * - worker 不在線時要講明白，否則「按了沒反應」會被誤認為程式壞了。
 */
export function AdminJobs() {
  const admin = useAdmin();
  // 前端只決定「按鈕要不要出現」；API 仍會檢查 job:run／admin:manage。
  const canRun = hasPermission(admin, "job:run");
  const canManage = hasPermission(admin, "admin:manage");

  const [data, setData] = useState<JobsOverview | null>(null);
  const [detail, setDetail] = useState<JobDetail | null>(null);
  const [expandedKey, setExpandedKey] = useState<number | null>(null);
  const [error, setError] = useState("");
  // 成功訊息會自動消失；用 id 讓連續兩次相同的訊息也能重新計時。
  const [notice, setNotice] = useState<{ id: number; text: string } | null>(null);
  const noticeId = useRef(0);
  const [loading, setLoading] = useState(true);
  const [busyKey, setBusyKey] = useState<number | null>(null);
  const [batches, setBatches] = useState<BatchInfo[] | null>(null);
  const [runTarget, setRunTarget] = useState<JobDefinition | null>(null);
  const [form, setForm] = useState<DefinitionFormState | null>(null);
  const [formError, setFormError] = useState("");

  // 展開中的任務明細：load() 需要它才能順便更新輸出，但不想讓 load 依賴 state
  // （否則每次輪詢都會重建 interval）。
  const detailRef = useRef<JobDetail | null>(null);
  useEffect(() => {
    detailRef.current = detail;
  }, [detail]);

  const showNotice = useCallback((text: string) => {
    noticeId.current += 1;
    setNotice({ id: noticeId.current, text });
  }, []);

  const clearNotice = useCallback(() => setNotice(null), []);

  // 「已排入佇列…」這類訊息五秒後自己消失，不用手動關。
  useAutoDismiss(notice, clearNotice);

  const load = useCallback(async () => {
    try {
      const overview = await fetchJobs();
      setData(overview);
      setError("");

      // 執行中的任務要跟著一起更新輸出，否則展開後 log 就停在那一步。
      const openId = detailRef.current?.id;
      if (openId !== undefined) {
        const latest = overview.recent.find((run) => run.id === openId);
        if (latest && isActiveStatus(latest.status)) {
          try {
            setDetail(await fetchJobDetail(openId));
          } catch {
            // 抓失敗就保留舊內容，避免畫面一閃一閃。
          }
        }
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // 目錄管理要先有「可選批次」清單（只在有 admin:manage 時抓一次）。
  useEffect(() => {
    if (!canManage || batches) return;
    let active = true;
    fetchBatches()
      .then((data) => {
        if (active) setBatches(data.batches);
      })
      .catch((e: unknown) => {
        if (active) setError((e as Error).message);
      });
    return () => {
      active = false;
    };
  }, [canManage, batches]);

  // 只有還有任務在排隊或執行時才輪詢；平常停在畫面上不打資料庫。
  useEffect(() => {
    if (!data || !hasActiveRun(data.recent)) return;
    const timer = window.setInterval(() => void load(), 3000);
    return () => window.clearInterval(timer);
  }, [data, load]);

  const act = useCallback(
    async (key: number | null, action: () => Promise<unknown>): Promise<boolean> => {
      setBusyKey(key);
      setError("");
      clearNotice();
      try {
        const result = await action();
        showNotice(
          result !== null &&
            typeof result === "object" &&
            "message" in result &&
            typeof (result as { message: unknown }).message === "string"
            ? (result as { message: string }).message
            : "已更新"
        );
        await load();
        return true;
      } catch (e) {
        setError((e as Error).message);
        return false;
      } finally {
        setBusyKey(null);
      }
    },
    [load]
  );

  async function saveSchedule(key: number, payload: SchedulePayload) {
    const saved = await act(key, () => updateSchedule(key, payload));
    // 存檔成功才收起編輯器；失敗時留著讓使用者改。
    if (saved) setExpandedKey(null);
  }

  function openCreateForm() {
    setFormError("");
    setForm({ mode: "create" });
  }

  function openEditForm(key: number) {
    const definition = data?.jobs.find((job) => job.key === key);
    if (!definition) return;
    setFormError("");
    setForm({ mode: "edit", definition });
  }

  async function submitDefinition(values: DefinitionFormValues) {
    const editing = form?.mode === "edit" ? form.definition : null;
    setBusyKey(editing ? editing.key : null);
    setFormError("");
    try {
      if (editing) {
        await updateDefinition(editing.key, {
          params: values.params,
          label: values.label,
          description: values.description,
          timeout_seconds: values.timeout_seconds,
          default_every_minutes: values.default_every_minutes,
          enabled: values.enabled,
        });
        showNotice("已儲存");
      } else {
        await createDefinition({
          script: values.script,
          params: values.params,
          label: values.label,
          description: values.description,
          estimated_seconds: values.estimated_seconds,
          timeout_seconds: values.timeout_seconds,
          default_every_minutes: values.default_every_minutes,
        });
        showNotice("已建立任務");
      }
      setForm(null);
      await load();
    } catch (e) {
      // 表單錯誤留在表單裡，不要蓋掉整頁的訊息。
      setFormError((e as Error).message);
    } finally {
      setBusyKey(null);
    }
  }

  async function toggleDetail(jobId: number) {
    if (detail?.id === jobId) {
      setDetail(null);
      return;
    }
    try {
      setDetail(await fetchJobDetail(jobId));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const worker = data ? workerSummary(data.workers) : null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
            批次任務
          </h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            {data ? `更新於 ${formatClock(data.generated_at)}` : "同步與推論的批次工作"}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {canManage && (
            <button type="button" className="btn btn-primary" onClick={() => void openCreateForm()}>
              新增任務
            </button>
          )}
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() => void load()}
            disabled={loading}
          >
            {loading ? "更新中…" : "重新整理"}
          </button>
        </div>
      </div>

      {worker && (
        <p
          className={`rounded-lg px-3 py-2 text-sm ${
            worker.online
              ? "bg-emerald-50 text-emerald-800 dark:bg-emerald-500/10 dark:text-emerald-300"
              : "bg-rose-50 text-rose-800 dark:bg-rose-500/10 dark:text-rose-300"
          }`}
        >
          {worker.text}
        </p>
      )}

      {error && (
        <div
          role="alert"
          className="flex flex-wrap items-center gap-3 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-500/10 dark:text-rose-300"
        >
          <span>{error}</span>
          <button type="button" className="btn btn-ghost" onClick={() => void load()}>
            重試
          </button>
        </div>
      )}

      {notice && (
        <p
          role="status"
          className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800 dark:bg-emerald-500/10 dark:text-emerald-300"
        >
          {notice.text}
        </p>
      )}

      {!data && loading && (
        <p className="text-sm text-slate-500 dark:text-slate-400" role="status">
          載入任務清單…
        </p>
      )}

      {data && (
        <>
          {form && batches && (
            <section className="card p-3 sm:p-4">
              <JobDefinitionForm
                mode={form.mode}
                definition={form.mode === "edit" ? form.definition : undefined}
                batches={batches}
                busy={busyKey !== null}
                error={formError}
                onSubmit={(values) => void submitDefinition(values)}
                onClose={() => {
                  setFormError("");
                  setForm(null);
                }}
              />
            </section>
          )}

          {runTarget && batches && (
            <section className="card p-3 sm:p-4">
              <h3 className="mb-2 font-medium">立即執行：{runTarget.label}</h3>
              <RunJobDialog
                job={runTarget}
                batches={batches}
                busy={busyKey !== null}
                error={formError}
                onClose={() => {
                  setFormError("");
                  setRunTarget(null);
                }}
                onSubmit={async (params) => {
                  const done = await act(runTarget.key, () =>
                    runJob(runTarget.key, params)
                  );
                  if (done) setRunTarget(null);
                }}
              />
            </section>
          )}

          <section className="card p-0">
            <div className="p-3 sm:p-4">
              <JobTable
                jobs={data.jobs}
                canRun={canRun}
                canManage={canManage}
                onlineRunners={onlineRunners(data.workers)}
                busyKey={busyKey}
                expandedKey={expandedKey}
                onRun={(key) =>
                  setRunTarget(data.jobs.find((job) => job.key === key) ?? null)
                }
                onSaveTrigger={(key, trigger) =>
                  void act(key, () => setDefinitionTrigger(key, trigger))
                }
                onCancel={(jobId) => void act(jobId, () => cancelJob(jobId))}
                onToggleEditor={(key) =>
                  setExpandedKey((current) => (current === key ? null : key))
                }
                onSaveSchedule={(key, payload) => void saveSchedule(key, payload)}
                smtpConfigured={data.smtp_configured}
                cooldownMinutes={data.alert_cooldown_minutes}
                onAddNotification={(key, email) =>
                  void act(key, () => addJobNotification(key, email))
                }
                onToggleNotification={(key, email, enabled) =>
                  void act(key, () => setJobNotificationEnabled(key, email, enabled))
                }
                onRemoveNotification={(key, email) =>
                  void act(key, () => removeJobNotification(key, email))
                }
                onTestNotification={(key, email) =>
                  void act(key, () => testJobNotification(key, email))
                }
                onSaveNotificationSettings={(key, minutes) =>
                  void act(key, () => updateNotificationSettings(key, minutes))
                }
                onEdit={openEditForm}
                onDelete={(key) => {
                  if (expandedKey === key) setExpandedKey(null);
                  void act(key, () => deleteDefinition(key));
                }}
              />
            </div>
          </section>

          <section className="card p-4 sm:p-5">
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              執行紀錄
            </h2>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
              只保留最近 20 筆與最後幾百行輸出；完整紀錄在伺服器上。
            </p>
            <div className="mt-2">
              <JobHistory
                runs={data.recent}
                detail={detail}
                onSelect={(jobId) => void toggleDetail(jobId)}
                canRun={canRun}
                onCancel={(jobId) => void act(jobId, () => cancelJob(jobId))}
              />
            </div>
          </section>
        </>
      )}
    </div>
  );
}

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test, vi } from "vitest";

vi.mock("@/lib/admin-jobs", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/admin-jobs")>();
  return {
    ...actual,
    fetchJobs: vi.fn(),
    fetchJobDetail: vi.fn(),
    runJob: vi.fn(),
    cancelJob: vi.fn(),
    updateSchedule: vi.fn(),
    setDefinitionTrigger: vi.fn(),
    previewSchedule: vi.fn(),
    fetchBatches: vi.fn(),
    createDefinition: vi.fn(),
    updateDefinition: vi.fn(),
    deleteDefinition: vi.fn(),
    addJobNotification: vi.fn(),
    setJobNotificationEnabled: vi.fn(),
    removeJobNotification: vi.fn(),
    testJobNotification: vi.fn(),
    updateNotificationSettings: vi.fn(),
  };
});

import {
  fetchJobs,
  fetchJobDetail,
  fetchBatches,
  addJobNotification,
  createDefinition,
  deleteDefinition,
  previewSchedule,
  removeJobNotification,
  setJobNotificationEnabled,
  testJobNotification,
  updateNotificationSettings,
  runJob,
  updateSchedule,
  updateDefinition,
  setDefinitionTrigger,
  type JobDefinition,
  type JobRun,
  type JobsOverview,
} from "@/lib/admin-jobs";
import { AdminProvider } from "@/lib/admin-context";
import type { AdminUser } from "@/lib/admin-api";
import AdminJobsPage from "./page";

const loadJobs = vi.mocked(fetchJobs);
const loadDetail = vi.mocked(fetchJobDetail);
const triggerRun = vi.mocked(runJob);
const saveSchedule = vi.mocked(updateSchedule);
const loadPreview = vi.mocked(previewSchedule);
const loadBatches = vi.mocked(fetchBatches);
const createJobDefinition = vi.mocked(createDefinition);
const removeJobDefinition = vi.mocked(deleteDefinition);
const addNotification = vi.mocked(addJobNotification);
const toggleNotification = vi.mocked(setJobNotificationEnabled);
const removeNotification = vi.mocked(removeJobNotification);
const sendTestNotification = vi.mocked(testJobNotification);
const saveNotificationSettings = vi.mocked(updateNotificationSettings);
const saveTrigger = vi.mocked(setDefinitionTrigger);

const SUPER_ADMIN: AdminUser = {
  id: 1,
  email: "max@wow.idv.tw",
  display_name: "Max",
  role: "super_admin",
  permissions: ["dashboard:view", "job:view", "job:run", "admin:manage"],
};

const REVIEWER: AdminUser = {
  ...SUPER_ADMIN,
  id: 2,
  role: "reviewer",
  permissions: ["dashboard:view", "job:view"],
};

const DEMO_BATCH = {
  module: "scripts.demo_job",
  label: "示範任務",
  summary: "示範用的批次任務。",
  runner: "server",
  timeout_seconds: 180,
  estimated_seconds: 10,
  default_every_minutes: 60,
  danger: false,
  params: [
    {
      name: "mode",
      label: "模式",
      type: "choice" as const,
      default: "sleep",
      required: false,
      min: null,
      max: null,
      choices: ["sleep", "fail", "long"],
      help: "",
    },
  ],
};

function jobDefinition(overrides: Partial<JobDefinition> = {}): JobDefinition {
  return {
    key: 1,
    label: "示範任務（成功）",
    description: "每秒印一行，共 10 行。",
    script: "scripts.demo_job",
    params: { mode: "sleep" },
    params_error: null,
    command: "python -m scripts.demo_job --mode sleep",
    trigger: null,
    runner: "server",
    estimated_seconds: 10,
    timeout_seconds: 120,
    cancellable: true,
    danger: false,
    enabled: true,
    alert_cooldown_minutes: null,
    notifications: [],
    schedule: {
      enabled: false,
      kind: "interval",
      every_minutes: 5,
      recurrence: null,
      next_run_at: null,
      last_enqueued_at: null,
    },
    last_job: null,
    ...overrides,
  };
}

function run(overrides: Partial<JobRun> = {}): JobRun {
  return {
    id: 9,
    key: 1,
    label: "示範任務（成功）",
    status: "succeeded",
    runner: "server",
    requested_at: "2026-11-02T10:00:00Z",
    started_at: "2026-11-02T10:00:01Z",
    finished_at: "2026-11-02T10:00:11Z",
    duration_seconds: 10,
    exit_code: 0,
    message: null,
    worker_id: "host:1",
    cancel_requested: false,
    alert_sent_at: null,
    alert_error: null,
    known: true,
    ...overrides,
  };
}

function overview(overrides: Partial<JobsOverview> = {}): JobsOverview {
  return {
    generated_at: "2026-11-02T10:00:00Z",
    jobs: [jobDefinition()],
    recent: [],
    workers: [
      {
        worker_id: "host:1",
        runner: "server",
        hostname: "wow-server",
        pid: 1,
        started_at: "2026-11-02T09:00:00Z",
        last_seen_at: "2026-11-02T09:59:59Z",
        online: true,
        seconds_since_seen: 2,
      },
    ],
    offline_seconds: 120,
    smtp_configured: true,
    alert_cooldown_minutes: 30,
    ...overrides,
  };
}

function renderPage(admin: AdminUser = SUPER_ADMIN) {
  return render(
    <AdminProvider admin={admin}>
      <AdminJobsPage />
    </AdminProvider>
  );
}

describe("批次任務頁", () => {
  beforeEach(() => {
    loadJobs.mockReset();
    loadDetail.mockReset();
    triggerRun.mockReset();
    saveSchedule.mockReset();
    loadPreview.mockReset();
    loadBatches.mockReset();
    loadBatches.mockResolvedValue({ batches: [DEMO_BATCH], problems: [] });
    createJobDefinition.mockReset();
    removeJobDefinition.mockReset();
    addNotification.mockReset();
    toggleNotification.mockReset();
    removeNotification.mockReset();
    sendTestNotification.mockReset();
    saveNotificationSettings.mockReset();
  });

  test("以列表顯示任務與 worker 狀態", async () => {
    loadJobs.mockResolvedValue(overview());

    renderPage();

    expect(await screen.findByText("示範任務（成功）")).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "任務" })).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "排程" })).toBeTruthy();
    expect(screen.getByText(/worker 上線中/)).toBeTruthy();
    expect(screen.getByText("停用")).toBeTruthy();
  });

  test("沒有 worker 時警告任務不會執行", async () => {
    loadJobs.mockResolvedValue(
      overview({ workers: [{ ...overview().workers[0], online: false }] })
    );

    renderPage();

    const banner = await screen.findByText(/沒有 worker 在線/);
    expect(banner.textContent).toContain("不會執行");
  });

  test("按下執行會呼叫 API 並顯示訊息", async () => {
    loadJobs.mockResolvedValue(overview());
    triggerRun.mockResolvedValue({
      message: "已排入佇列，等待 worker 執行",
      job: run({ status: "pending" }),
    });

    renderPage();
    await screen.findByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "執行" }));
    await user.click(screen.getByRole("button", { name: "以這些參數執行" }));

    await waitFor(() =>
      expect(triggerRun).toHaveBeenCalledWith(1, { mode: "sleep" })
    );
    expect((await screen.findByRole("status")).textContent).toContain("已排入佇列");
  });

  test("執行中時同一列只顯示取消", async () => {
    const running = run({ status: "running", duration_seconds: 12.5, finished_at: null });
    loadJobs.mockResolvedValue(
      overview({
        jobs: [jobDefinition({ last_job: running })],
        recent: [running],
      })
    );

    renderPage();
    await screen.findAllByText("示範任務（成功）");

    expect(screen.queryByRole("button", { name: "執行" })).toBeNull();
    // 表格列與紀錄列各有一個取消。
    expect(screen.getAllByRole("button", { name: "取消" }).length).toBeGreaterThan(0);
  });

  test("審核人員是唯讀", async () => {
    loadJobs.mockResolvedValue(overview());

    renderPage(REVIEWER);

    await screen.findByText("示範任務（成功）");
    expect(screen.queryByRole("button", { name: "執行" })).toBeNull();
    expect(screen.queryByRole("button", { name: "排程" })).toBeNull();
    expect(screen.getByText("唯讀")).toBeTruthy();
  });

  test("執行失敗時顯示後端訊息", async () => {
    loadJobs.mockResolvedValue(overview());
    triggerRun.mockRejectedValue(new Error("這個任務已在排隊或執行中"));

    renderPage();
    await screen.findByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "執行" }));
    await user.click(screen.getByRole("button", { name: "以這些參數執行" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("已在排隊或執行中");
  });

  test("展開執行紀錄會載入輸出", async () => {
    const finished = run();
    loadJobs.mockResolvedValue(overview({ recent: [finished] }));
    loadDetail.mockResolvedValue({ ...finished, log_tail: "第 10/10 步" });

    renderPage();
    await screen.findAllByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "輸出" }));

    expect(await screen.findByText("第 10/10 步")).toBeTruthy();
    expect(loadDetail).toHaveBeenCalledWith(9);
  });

  test("執行中的輸出會跟著清單更新", async () => {
    const running = run({ id: 9, status: "running", finished_at: null });
    loadJobs.mockResolvedValue(overview({ recent: [running] }));
    loadDetail.mockResolvedValueOnce({ ...running, log_tail: "第 1 步" });
    loadDetail.mockResolvedValue({ ...running, log_tail: "第 2 步" });

    renderPage();
    await screen.findAllByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "輸出" }));
    expect(await screen.findByText("第 1 步")).toBeTruthy();

    // 清單更新（輪詢或手動重新整理）之後，展開中的輸出也要跟著重抓。
    await user.click(screen.getByRole("button", { name: "重新整理" }));

    expect(await screen.findByText("第 2 步")).toBeTruthy();
    expect(loadDetail.mock.calls.length).toBeGreaterThanOrEqual(2);
  });

  test("已結束的任務不會一直重抓輸出", async () => {
    const finished = run();
    loadJobs.mockResolvedValue(overview({ recent: [finished] }));
    loadDetail.mockResolvedValue({ ...finished, log_tail: "完成了" });

    renderPage();
    await screen.findAllByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "輸出" }));
    await screen.findByText("完成了");
    expect(loadDetail).toHaveBeenCalledTimes(1);

    await user.click(screen.getByRole("button", { name: "重新整理" }));
    await screen.findAllByText("示範任務（成功）");

    // 已經結束的任務不必再打一次明細。
    expect(loadDetail).toHaveBeenCalledTimes(1);
  });

  test("排程可切成指定時間並儲存", async () => {
    loadJobs.mockResolvedValue(overview());
    loadPreview.mockResolvedValue({
      next_runs: ["2026-12-01T03:00:00+08:00"],
      warning: null,
    });
    saveSchedule.mockResolvedValue(jobDefinition());

    renderPage();
    await screen.findByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "排程" }));

    // 編輯器展開後才有「指定時間」與 chips。
    await user.click(screen.getByLabelText("指定時間"));
    await user.click(screen.getByLabelText("月 11"));
    await user.click(screen.getByLabelText("日 1"));

    expect(
      await screen.findByText(/下次執行/, {}, { timeout: 2000 })
    ).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "儲存排程" }));

    await waitFor(() => expect(saveSchedule).toHaveBeenCalled());
    const [key, payload] = saveSchedule.mock.calls[0];
    expect(key).toBe(1);
    expect(payload.kind).toBe("calendar");
    expect(payload.enabled).toBe(true);
    expect(payload.recurrence).toEqual({
      months: [11],
      days: [1],
      hours: [3],
      minutes: [0],
    });
  });

  test("無法執行的排程組合顯示警告", async () => {
    loadJobs.mockResolvedValue(overview());
    loadPreview.mockResolvedValue({
      next_runs: [],
      warning: "這個組合永遠不會執行，請調整月或日",
    });

    renderPage();
    await screen.findByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "排程" }));
    await user.click(screen.getByLabelText("指定時間"));

    const alert = await screen.findByRole("alert", {}, { timeout: 2000 });
    expect(alert.textContent).toContain("永遠不會執行");
  });
});

  test("沒有在線 worker 時不能按執行", async () => {
    loadJobs.mockResolvedValue(
      overview({ workers: [{ ...overview().workers[0], online: false }] })
    );

    renderPage();

    await screen.findByText("示範任務（成功）");
    const runButton = screen.getByRole("button", { name: "執行" }) as HTMLButtonElement;
    expect(runButton.disabled).toBe(true);
    expect(screen.getByText(/需要 server worker 在線/)).toBeTruthy();
  });

  test("停用的任務不能執行", async () => {
    loadJobs.mockResolvedValue(
      overview({ jobs: [jobDefinition({ enabled: false })] })
    );

    renderPage();

    await screen.findByText("示範任務（成功）");
    expect(
      (screen.getByRole("button", { name: "執行" }) as HTMLButtonElement).disabled
    ).toBe(true);
    expect(screen.getByText("任務已停用")).toBeTruthy();
  });

  test("審核人員看不到新增與編輯", async () => {
    loadJobs.mockResolvedValue(overview());

    renderPage(REVIEWER);

    await screen.findByText("示範任務（成功）");
    expect(screen.queryByRole("button", { name: "新增任務" })).toBeNull();
    expect(screen.queryByRole("button", { name: "編輯" })).toBeNull();
  });

  test("超級管理員可以新增任務", async () => {
    loadJobs.mockResolvedValue(overview());
    loadBatches.mockResolvedValue({ batches: [DEMO_BATCH], problems: [] });
    createJobDefinition.mockResolvedValue(jobDefinition({ key: 7 }));

    renderPage();
    await screen.findByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "新增任務" }));

    await user.type(screen.getByLabelText("名稱"), "我的任務");
    await user.click(screen.getByRole("button", { name: "建立任務" }));

    await waitFor(() => expect(createJobDefinition).toHaveBeenCalled());
    const payload = createJobDefinition.mock.calls[0][0];
    expect(payload.script).toBe("scripts.demo_job");
    expect(payload.params).toEqual({ mode: "sleep" });
    expect(payload.label).toBe("我的任務");
    // key 由伺服器配發，前端不再送出。
    expect("key" in payload).toBe(false);
  });

  test("在 B 的排程裡設定前置 A", async () => {
    const successJob = jobDefinition({ key: 1 });
    const failJob = jobDefinition({
      key: 2,
      label: "示範任務（失敗）",
      params: { mode: "fail" },
    });
    loadJobs.mockResolvedValue(overview({ jobs: [successJob, failJob] }));
    saveTrigger.mockResolvedValue(failJob);

    renderPage();
    await screen.findByText("示範任務（失敗）");

    const user = userEvent.setup();
    // 兩列都有「排程」，第二列是 demo.fail（要被觸發的那個）。
    await user.click(screen.getAllByRole("button", { name: "排程" })[1]);

    // 前置任務的下拉在排程頁籤裡。
    await user.selectOptions(screen.getByLabelText("前置任務"), "1");
    await user.selectOptions(screen.getByLabelText("觸發條件"), "failure");
    await user.click(screen.getByRole("button", { name: "儲存前置任務" }));

    await waitFor(() =>
      expect(saveTrigger).toHaveBeenCalledWith(2, {
        key: 1,
        condition: "failure",
      })
    );
  });

  test("通知按鈕直接開通知頁籤", async () => {
    loadJobs.mockResolvedValue(overview());

    renderPage();
    await screen.findByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "通知" }));

    expect(
      screen.getByRole("tab", { name: /通知/ }).getAttribute("aria-selected")
    ).toBe("true");
  });

  test("編輯可以停用任務", async () => {
    loadJobs.mockResolvedValue(overview());

    renderPage();
    await screen.findByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByText("編輯"));
    await user.click(screen.getByLabelText(/啟用/));

    const save = screen.getByRole("button", { name: "儲存" });
    await user.click(save);

    await waitFor(() => expect(vi.mocked(updateDefinition)).toHaveBeenCalled());
    const [, payload] = vi.mocked(updateDefinition).mock.calls[0];
    expect(payload.enabled).toBe(false);
  });

  test("刪除任務要按兩次確認才會呼叫 API", async () => {
    loadJobs.mockResolvedValue(overview());
    removeJobDefinition.mockResolvedValue(undefined);

    renderPage();
    await screen.findByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "刪除" }));

    // 第一次只是展開確認，還沒有打 API。
    expect(removeJobDefinition).not.toHaveBeenCalled();
    expect(screen.getByText(/確定刪除「示範任務（成功）」/)).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "確定刪除" }));

    await waitFor(() =>
      expect(removeJobDefinition).toHaveBeenCalledWith(1)
    );
  });

  test("可以取消刪除", async () => {
    loadJobs.mockResolvedValue(overview());

    renderPage();
    await screen.findByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "刪除" }));
    await user.click(screen.getByRole("button", { name: "取消" }));

    expect(screen.queryByText(/確定刪除「/)).toBeNull();
    expect(removeJobDefinition).not.toHaveBeenCalled();
  });

  test("任務執行中時不能刪除", async () => {
    const running = run({ status: "running", finished_at: null });
    loadJobs.mockResolvedValue(
      overview({ jobs: [jobDefinition({ last_job: running })], recent: [running] })
    );

    renderPage();
    await screen.findAllByText("示範任務（成功）");

    expect(
      (screen.getByRole("button", { name: "刪除" }) as HTMLButtonElement).disabled
    ).toBe(true);
  });

  test("展開排程區塊時可以看到失敗通知", async () => {
    loadJobs.mockResolvedValue(
      overview({
        jobs: [
          jobDefinition({
            notifications: [
              { email: "ops@wow.idv.tw", enabled: true },
              { email: "old@wow.idv.tw", enabled: false },
            ],
          }),
        ],
      })
    );

    renderPage();
    await screen.findByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "排程" }));
    await user.click(screen.getByRole("tab", { name: /通知/ }));

    expect(screen.getByText("ops@wow.idv.tw")).toBeTruthy();
    expect(screen.getByText("已停用")).toBeTruthy();
    expect(screen.getByText(/30 分鐘內最多一封/)).toBeTruthy();
  });

  test("展開後預設是排程頁籤，可以切到通知", async () => {
    loadJobs.mockResolvedValue(
      overview({
        jobs: [jobDefinition({ notifications: [{ email: "ops@wow.idv.tw", enabled: true }] })],
      })
    );

    renderPage();
    await screen.findByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "排程" }));

    // 預設顯示排程；通知頁籤的標籤帶數量。
    expect(screen.getByText("指定時間")).toBeTruthy();
    expect(
      screen.getByRole("tab", { name: "通知（1）" }).getAttribute("aria-selected")
    ).toBe("false");

    await user.click(screen.getByRole("tab", { name: "通知（1）" }));

    expect(
      screen.getByRole("tab", { name: "通知（1）" }).getAttribute("aria-selected")
    ).toBe("true");
    expect(screen.getByText("ops@wow.idv.tw")).toBeTruthy();
    expect(screen.queryByText("指定時間")).toBeNull();
  });

  test("通知頁籤也能把面板收起來", async () => {
    loadJobs.mockResolvedValue(
      overview({
        jobs: [jobDefinition({ notifications: [{ email: "ops@wow.idv.tw", enabled: true }] })],
      })
    );

    renderPage();
    await screen.findByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "排程" }));
    await user.click(screen.getByRole("tab", { name: /通知/ }));
    expect(screen.getByText("ops@wow.idv.tw")).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "收起" }));

    expect(screen.queryByRole("tab", { name: /通知/ })).toBeNull();
    expect(screen.queryByText("ops@wow.idv.tw")).toBeNull();
  });

  test("新增通知信箱", async () => {
    loadJobs.mockResolvedValue(overview());
    addNotification.mockResolvedValue(jobDefinition());

    renderPage();
    await screen.findByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "排程" }));
    await user.click(screen.getByRole("tab", { name: /通知/ }));
    await user.type(
      screen.getByLabelText("示範任務（成功） 的通知信箱"),
      "new@wow.idv.tw"
    );
    await user.click(screen.getByRole("button", { name: "新增" }));

    await waitFor(() =>
      expect(addNotification).toHaveBeenCalledWith(1, "new@wow.idv.tw")
    );
  });

  test("停用與移除通知信箱", async () => {
    loadJobs.mockResolvedValue(
      overview({
        jobs: [
          jobDefinition({
            notifications: [{ email: "ops@wow.idv.tw", enabled: true }],
          }),
        ],
      })
    );
    toggleNotification.mockResolvedValue(jobDefinition());
    removeNotification.mockResolvedValue(jobDefinition());

    renderPage();
    await screen.findByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "排程" }));
    await user.click(screen.getByRole("tab", { name: /通知/ }));

    await user.click(screen.getByRole("button", { name: "停用" }));
    await waitFor(() =>
      expect(toggleNotification).toHaveBeenCalledWith(
        1,
        "ops@wow.idv.tw",
        false
      )
    );

    await user.click(screen.getByRole("button", { name: "移除" }));
    await waitFor(() =>
      expect(removeNotification).toHaveBeenCalledWith(1, "ops@wow.idv.tw")
    );
  });

  test("SMTP 未設定時提醒通知不會寄出", async () => {
    loadJobs.mockResolvedValue(overview({ smtp_configured: false }));

    renderPage();
    await screen.findByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "排程" }));
    await user.click(screen.getByRole("tab", { name: /通知/ }));

    expect(screen.getByText(/SMTP 未設定/)).toBeTruthy();
  });

  test("沒有收件人時說明不會通知任何人", async () => {
    loadJobs.mockResolvedValue(overview());

    renderPage();
    await screen.findByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "排程" }));
    await user.click(screen.getByRole("tab", { name: /通知/ }));

    expect(screen.getByText(/不會通知任何人/)).toBeTruthy();
  });

  test("可以寄測試信，不受冷卻影響", async () => {
    loadJobs.mockResolvedValue(
      overview({
        jobs: [
          jobDefinition({
            notifications: [{ email: "ops@wow.idv.tw", enabled: true }],
          }),
        ],
      })
    );
    sendTestNotification.mockResolvedValue({ message: "測試信已寄出" });

    renderPage();
    await screen.findByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "排程" }));
    await user.click(screen.getByRole("tab", { name: /通知/ }));
    await user.click(screen.getByRole("button", { name: "測試" }));

    await waitFor(() =>
      expect(sendTestNotification).toHaveBeenCalledWith(1, "ops@wow.idv.tw")
    );
    expect((await screen.findByRole("status")).textContent).toContain("測試信已寄出");
  });

  test("SMTP 未設定時不能寄測試信", async () => {
    loadJobs.mockResolvedValue(
      overview({
        jobs: [
          jobDefinition({
            notifications: [{ email: "ops@wow.idv.tw", enabled: true }],
          }),
        ],
        smtp_configured: false,
      })
    );

    renderPage();
    await screen.findByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "排程" }));
    await user.click(screen.getByRole("tab", { name: /通知/ }));

    expect(
      (screen.getByRole("button", { name: "測試" }) as HTMLButtonElement).disabled
    ).toBe(true);
  });

  test("可以設定這個任務的冷卻分鐘數", async () => {
    loadJobs.mockResolvedValue(
      overview({
        jobs: [jobDefinition({ notifications: [{ email: "ops@wow.idv.tw", enabled: true }] })],
      })
    );
    saveNotificationSettings.mockResolvedValue(jobDefinition());

    renderPage();
    await screen.findByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "排程" }));
    await user.click(screen.getByRole("tab", { name: /通知/ }));

    // 沒有覆寫時，輸入框提示全域值。
    expect(screen.getByText(/跟隨全域 30 分鐘/)).toBeTruthy();

    await user.type(screen.getByLabelText("冷卻"), "5");
    await user.click(screen.getByRole("button", { name: "儲存冷卻" }));

    await waitFor(() =>
      expect(saveNotificationSettings).toHaveBeenCalledWith(1, 5)
    );
  });

  test("清空冷卻代表跟隨全域", async () => {
    loadJobs.mockResolvedValue(
      overview({
        jobs: [
          jobDefinition({
            alert_cooldown_minutes: 5,
            notifications: [{ email: "ops@wow.idv.tw", enabled: true }],
          }),
        ],
      })
    );
    saveNotificationSettings.mockResolvedValue(jobDefinition());

    renderPage();
    await screen.findByText("示範任務（成功）");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "排程" }));
    await user.click(screen.getByRole("tab", { name: /通知/ }));

    const input = screen.getByLabelText("冷卻") as HTMLInputElement;
    expect(input.value).toBe("5");

    await user.clear(input);
    await user.click(screen.getByRole("button", { name: "儲存冷卻" }));

    await waitFor(() =>
      expect(saveNotificationSettings).toHaveBeenCalledWith(1, null)
    );
  });

  test("上次執行顯示通知結果", async () => {
    const notified = run({
      alert_sent_at: "2026-11-02T10:00:05Z",
      alert_error: null,
    });
    loadJobs.mockResolvedValue(
      overview({ jobs: [jobDefinition({ last_job: notified })], recent: [notified] })
    );

    renderPage();
    await screen.findAllByText("示範任務（成功）");

    // 任務列與執行紀錄各會出現一次。
    expect(screen.getAllByText(/已通知/).length).toBeGreaterThan(0);
  });

  test("通知寄送失敗時顯示提示", async () => {
    const failed = run({ alert_error: "SMTP 掛了" });
    loadJobs.mockResolvedValue(
      overview({ jobs: [jobDefinition({ last_job: failed })], recent: [failed] })
    );

    renderPage();
    await screen.findAllByText("示範任務（成功）");

    expect(screen.getByText("通知寄送失敗")).toBeTruthy();
  });

  test("執行紀錄會顯示通知結果", async () => {
    const notified = run({ id: 31, alert_sent_at: "2026-11-02T10:00:05Z" });
    const skipped = run({ id: 32, status: "failed", alert_error: "SMTP 掛了" });
    const plain = run({ id: 33 });

    loadJobs.mockResolvedValue(
      overview({ recent: [notified, skipped, plain] })
    );

    renderPage();
    await screen.findAllByText("示範任務（成功）");

    // 任務列與執行紀錄各會出現一次。
    expect(screen.getAllByText(/已通知/).length).toBeGreaterThan(0);
    const failed = screen.getByText("寄送失敗");
    expect(failed.getAttribute("title")).toBe("SMTP 掛了");
    // 成功或沒寄的那筆顯示破折號。
    expect(screen.getAllByText("—").length).toBeGreaterThan(0);
  });

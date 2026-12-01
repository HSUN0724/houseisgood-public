import { describe, expect, test } from "vitest";

import {
  describeRecurrence,
  formatAgo,
  formatClock,
  formatDuration,
  hasActiveRun,
  isActiveStatus,
  onlineRunners,
  scheduleSummary,
  toggleNumber,
  workerSummary,
  type JobRun,
  type JobSchedule,
  type JobWorker,
} from "./admin-jobs";

function run(overrides: Partial<JobRun> = {}): JobRun {
  return {
    id: 1,
    key: 1,
    label: "示範任務（成功）",
    status: "succeeded",
    runner: "server",
    requested_at: "2026-11-02T10:00:00Z",
    started_at: null,
    finished_at: null,
    duration_seconds: null,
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

function worker(overrides: Partial<JobWorker> = {}): JobWorker {
  return {
    worker_id: "host:1",
    runner: "server",
    hostname: "wow-server",
    pid: 1,
    started_at: "2026-11-02T09:00:00Z",
    last_seen_at: "2026-11-02T10:00:00Z",
    online: true,
    seconds_since_seen: 3,
    ...overrides,
  };
}

describe("formatDuration", () => {
  test("不到十秒保留一位小數", () => {
    expect(formatDuration(0.4)).toBe("0.4 秒");
    expect(formatDuration(9.6)).toBe("9.6 秒");
  });

  test("十秒以上不顯示小數", () => {
    expect(formatDuration(45.2)).toBe("45 秒");
  });

  test("超過一分鐘換算成分秒", () => {
    expect(formatDuration(60)).toBe("1 分");
    expect(formatDuration(125)).toBe("2 分 5 秒");
  });

  test("沒跑完或沒開始", () => {
    expect(formatDuration(null)).toBe("—");
  });
});

describe("formatAgo", () => {
  test("秒、分鐘、小時", () => {
    expect(formatAgo(0.4)).toBe("剛剛");
    expect(formatAgo(3)).toBe("3 秒前");
    expect(formatAgo(90)).toBe("1 分鐘前");
    expect(formatAgo(7200)).toBe("2 小時前");
  });
});

function schedule(overrides: Partial<JobSchedule> = {}): JobSchedule {
  return {
    enabled: false,
    kind: "interval",
    every_minutes: 5,
    recurrence: null,
    next_run_at: null,
    last_enqueued_at: null,
    ...overrides,
  };
}

describe("scheduleSummary", () => {
  test("停用", () => {
    expect(scheduleSummary(schedule())).toBe("停用");
  });

  test("每隔 N 分鐘", () => {
    expect(
      scheduleSummary(schedule({ enabled: true, every_minutes: 15 }))
    ).toBe("每 15 分鐘");
  });

  test("指定時間", () => {
    expect(
      scheduleSummary(
        schedule({
          enabled: true,
          kind: "calendar",
          every_minutes: null,
          recurrence: { months: [], days: [1], hours: [3], minutes: [0] },
        })
      )
    ).toBe("每月 1 日 03:00");
  });
});

describe("describeRecurrence", () => {
  test("每天", () => {
    expect(
      describeRecurrence({ months: [], days: [], hours: [9, 21], minutes: [0] })
    ).toBe("每天 09:00、21:00");
  });

  test("每月某日", () => {
    expect(
      describeRecurrence({ months: [], days: [1, 15], hours: [3], minutes: [0] })
    ).toBe("每月 1、15 日 03:00");
  });

  test("每年某月某日", () => {
    expect(
      describeRecurrence({ months: [11], days: [1], hours: [3], minutes: [0] })
    ).toBe("每年 11 月 1 日 03:00");
  });

  test("只指定月份", () => {
    expect(
      describeRecurrence({ months: [12], days: [], hours: [3], minutes: [0] })
    ).toBe("每年 12 月每天 03:00");
  });

  test("時間太多時只列前三個", () => {
    const text = describeRecurrence({
      months: [],
      days: [],
      hours: [0, 1],
      minutes: [0, 30],
    });

    expect(text).toContain("00:00、00:30、01:00");
    expect(text).toContain("等 4 個時間");
  });

  test("沒有選時間", () => {
    expect(
      describeRecurrence({ months: [], days: [], hours: [], minutes: [] })
    ).toContain("（未選時間）");
  });
});

describe("toggleNumber", () => {
  test("加入時保持排序", () => {
    expect(toggleNumber([5], 1)).toEqual([1, 5]);
  });

  test("已存在時移除", () => {
    expect(toggleNumber([1, 5], 5)).toEqual([1]);
  });
});

describe("formatClock", () => {
  test("本地時區的 HH:mm", () => {
    const local = new Date(2026, 10, 2, 8, 5);
    expect(formatClock(local.toISOString())).toBe("08:05");
  });

  test("沒有時間", () => {
    expect(formatClock(null)).toBe("—");
  });
});

describe("workerSummary", () => {
  test("沒有 worker 時要說清楚任務不會跑", () => {
    const summary = workerSummary([worker({ online: false })]);

    expect(summary.online).toBe(false);
    expect(summary.text).toContain("不會執行");
  });

  test("有 worker 時只顯示上線中", () => {
    const summary = workerSummary([worker()]);

    expect(summary.online).toBe(true);
    // 主機名稱與秒數不再顯示，畫面保持簡潔。
    expect(summary.text).toBe("worker 上線中");
  });
});

describe("執行中的判斷", () => {
  test("只有排隊與執行中算進行中", () => {
    expect(isActiveStatus("pending")).toBe(true);
    expect(isActiveStatus("running")).toBe(true);
    expect(isActiveStatus("succeeded")).toBe(false);
    expect(isActiveStatus("failed")).toBe(false);
    expect(isActiveStatus("cancelled")).toBe(false);
  });

  test("有進行中的任務才需要輪詢", () => {
    expect(hasActiveRun([run({ status: "succeeded" })])).toBe(false);
    expect(hasActiveRun([run({ status: "running" })])).toBe(true);
  });
});

describe("onlineRunners", () => {
  test("只回在線的 runner", () => {
    const runners = onlineRunners([
      worker({ worker_id: "a", runner: "server", online: true }),
      worker({ worker_id: "b", runner: "windows", online: false }),
    ]);

    expect([...runners]).toEqual(["server"]);
  });

  test("沒有 worker 時是空集合", () => {
    expect(onlineRunners([]).size).toBe(0);
  });
});

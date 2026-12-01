import { describe, expect, test } from "vitest";

import {
  FRESHNESS_TONE,
  formatBytes,
  formatNumber,
  formatTimestamp,
  landlordStatusLabel,
  percent,
  polylinePoints,
  relativeTime,
  staleAlerts,
  thresholdGroups,
  thresholdHint,
  trendStats,
  type FreshnessItem,
} from "./admin-dashboard";

const NOW = new Date("2026-11-01T10:40:00Z");

function item(overrides: Partial<FreshnessItem>): FreshnessItem {
  return {
    key: "crawl_scan",
    label: "591 列表掃描",
    last_at: "2026-10-30T18:16:25Z",
    age_hours: 40.4,
    warn_hours: 24,
    stale_hours: 36,
    status: "stale",
    ...overrides,
  };
}

describe("relativeTime", () => {
  test("不到一分鐘顯示剛剛", () => {
    expect(relativeTime("2026-11-01T10:39:40Z", NOW)).toBe("剛剛");
  });

  test("伺服器時間略快時不會顯示負數", () => {
    expect(relativeTime("2026-11-01T10:45:00Z", NOW)).toBe("剛剛");
  });

  test("分鐘與小時", () => {
    expect(relativeTime("2026-11-01T10:35:00Z", NOW)).toBe("5 分鐘前");
    expect(relativeTime("2026-11-01T09:40:00Z", NOW)).toBe("1 小時前");
  });

  test("超過一天顯示天數", () => {
    expect(relativeTime("2026-10-31T10:40:00Z", NOW)).toBe("1 天前");
    // 40 小時換算成天數，不會出現「40 小時前」。
    expect(relativeTime("2026-10-30T18:16:25Z", NOW)).toBe("1 天前");
  });

  test("從未執行", () => {
    expect(relativeTime(null, NOW)).toBe("從未執行");
  });
});

describe("percent", () => {
  test("一位小數", () => {
    expect(percent(1057, 11847)).toBe("8.9%");
  });

  test("分母為 0 時不顯示 NaN", () => {
    expect(percent(10, 0)).toBe("—");
  });
});

describe("formatBytes", () => {
  test("MB 以上不顯示多餘小數", () => {
    expect(formatBytes(291_485_375)).toBe("278 MB");
  });

  test("小單位保留一位小數", () => {
    expect(formatBytes(1536)).toBe("1.5 KB");
  });

  test("0 或無效值", () => {
    expect(formatBytes(0)).toBe("—");
    expect(formatBytes(Number.NaN)).toBe("—");
  });
});

describe("formatTimestamp", () => {
  test("使用本地時區的 MM/DD HH:mm", () => {
    // 用本地時間建日期，測試就不會受執行環境時區影響。
    const local = new Date(2026, 10, 1, 9, 5);
    expect(formatTimestamp(local.toISOString())).toBe("11/01 09:05");
  });

  test("沒有時間時顯示破折號", () => {
    expect(formatTimestamp(null)).toBe("—");
  });
});

describe("staleAlerts", () => {
  test("只挑紅燈", () => {
    const items = [
      item({ key: "a", status: "stale" }),
      item({ key: "b", status: "warn" }),
      item({ key: "c", status: "ok" }),
    ];

    expect(staleAlerts(items).map((entry) => entry.key)).toEqual(["a"]);
  });
});

describe("landlordStatusLabel", () => {
  test("已知狀態轉成中文", () => {
    expect(landlordStatusLabel("unpublished")).toBe("未發布");
  });

  test("未知狀態照原樣顯示，不會變成空白", () => {
    expect(landlordStatusLabel("archived")).toBe("archived");
  });
});

describe("formatNumber", () => {
  test("加上千分位", () => {
    expect(formatNumber(11847)).toBe("11,847");
  });
});

describe("FRESHNESS_TONE", () => {  test("三種狀態都有文字，不只靠顏色", () => {
    for (const status of ["ok", "warn", "stale"] as const) {
      const tone = FRESHNESS_TONE[status];
      expect(tone.label.length).toBeGreaterThan(0);
      // class 只出現在 lib/，Tailwind 的 content 沒涵蓋 lib/ 就會被 purge。
      expect(tone.badge).toContain("bg-");
      expect(tone.badge).toContain("text-");
    }
  });

  test("三種狀態的文字互不相同", () => {
    const labels = Object.values(FRESHNESS_TONE).map((tone) => tone.label);
    expect(new Set(labels).size).toBe(3);
  });
});

describe("thresholdGroups", () => {
  test("依門檻分組，順序照項目出現的順序", () => {
    const items = [
      item({ key: "crawl_scan", label: "591 列表掃描", warn_hours: 24, stale_hours: 36 }),
      item({ key: "crawl_detail", label: "591 詳情抓取", warn_hours: 24, stale_hours: 36 }),
      item({ key: "renovation", label: "裝潢等級", warn_hours: 72, stale_hours: 168 }),
      item({ key: "bathroom", label: "浴室乾濕分離", warn_hours: 72, stale_hours: 168 }),
    ];

    const groups = thresholdGroups(items);

    expect(groups).toEqual([
      { warn_hours: 24, stale_hours: 36, labels: ["591 列表掃描", "591 詳情抓取"] },
      {
        warn_hours: 72,
        stale_hours: 168,
        labels: ["裝潢等級", "浴室乾濕分離"],
      },
    ]);
  });

  test("沒有項目時不會產生空的一行", () => {
    expect(thresholdGroups([])).toEqual([]);
  });

  test("小字文字", () => {
    expect(
      thresholdHint({
        warn_hours: 24,
        stale_hours: 36,
        labels: ["591 列表掃描", "家具推論"],
      })
    ).toBe("24／36 小時：591 列表掃描、家具推論");
  });
});


describe("polylinePoints", () => {
  test("把序列攤成 0..width 的座標", () => {
    expect(polylinePoints([0, 10, 5], 10, 100, 100)).toBe(
      "0.0,100.0 50.0,0.0 100.0,50.0"
    );
  });

  test("最大值為 0 時不會除以零", () => {
    expect(polylinePoints([0, 0], 0, 100, 100)).toBe(
      "0.0,100.0 100.0,100.0"
    );
  });

  test("只有一點時畫成水平線", () => {
    expect(polylinePoints([7], 7, 100, 100)).toBe("0,50 100,50");
  });

  test("空序列不回傳座標", () => {
    expect(polylinePoints([], 10)).toBe("");
  });
});

describe("trendStats", () => {
  test("合計與單日最大值", () => {
    expect(trendStats([1, 5, 2])).toEqual({ total: 8, max: 5 });
  });

  test("空序列", () => {
    expect(trendStats([])).toEqual({ total: 0, max: 0 });
  });
});

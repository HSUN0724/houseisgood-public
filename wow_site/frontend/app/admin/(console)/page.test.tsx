import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test, vi } from "vitest";

vi.mock("@/lib/admin-dashboard", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/admin-dashboard")>();
  return { ...actual, fetchDashboard: vi.fn(), fetchTrends: vi.fn() };
});

import {
  fetchDashboard,
  fetchTrends,
  type AdminDashboardData,
} from "@/lib/admin-dashboard";
import AdminDashboardPage from "./page";

const loadDashboard = vi.mocked(fetchDashboard);
const loadTrends = vi.mocked(fetchTrends);

function trends(days = 30) {
  const dates = Array.from({ length: days }, (_, index) => {
    const date = new Date(Date.UTC(2026, 10, 1 - (days - 1 - index)));
    return date.toISOString().slice(0, 10);
  });
  const series = (value: number) =>
    dates.map((date, index) => ({ date, count: index === days - 1 ? value : 0 }));

  return {
    generated_at: "2026-11-01T10:40:00Z",
    days,
    new_listings: series(12),
    delisted: series(3),
    new_users: series(1),
    logins: series(4),
  };
}

const DATA: AdminDashboardData = {
  generated_at: "2026-11-01T10:40:00Z",
  listings: {
    total: 24686,
    active: 11847,
    new_today: 0,
    delisted_today: 0,
    new_7d: 14247,
  },
  freshness: [
    {
      key: "crawl_scan",
      label: "591 列表掃描",
      last_at: "2026-10-30T18:16:25Z",
      age_hours: 40.4,
      warn_hours: 24,
      stale_hours: 36,
      status: "stale",
    },
    {
      key: "furniture",
      label: "家具推論",
      last_at: "2026-10-30T18:56:22Z",
      age_hours: 40.0,
      warn_hours: 24,
      stale_hours: 36,
      status: "stale",
    },
    {
      key: "renovation",
      label: "裝潢等級",
      last_at: "2026-11-01T08:25:50Z",
      age_hours: 2.2,
      warn_hours: 72,
      stale_hours: 168,
      status: "ok",
    },
  ],
  quality: [{ key: "no_renovation", label: "無裝潢推估", count: 1057 }],
  members: {
    users: 10,
    users_today: 1,
    active_7d: 10,
    sessions: 12,
    favorites: 11,
    conversations: 27,
  },
  landlord: { by_status: { unpublished: 1, published: 0, withdrawn: 0 } },
  system: {
    db_size_bytes: 291_485_375,
    alembic_current: "20261102_01",
    alembic_head: "20261102_01",
    alembic_in_sync: true,
    app_version: "1.1.0",
    environment: "production",
  },
};

function allOk(): AdminDashboardData {
  return {
    ...DATA,
    freshness: DATA.freshness.map((entry) => ({ ...entry, status: "ok" })),
  };
}

describe("後台儀表板", () => {
  beforeEach(() => {
    loadDashboard.mockReset();
    loadTrends.mockReset();
    loadTrends.mockResolvedValue(trends());
  });

  test("顯示房源、會員與資料品質的數字", async () => {
    loadDashboard.mockResolvedValue(DATA);

    render(<AdminDashboardPage />);

    // 上架中 11,847；百分比以 active 為分母（1057 / 11847 = 8.9%）
    expect(await screen.findByText("11,847")).toBeTruthy();
    expect(screen.getByText("8.9%")).toBeTruthy();
    expect(screen.getByText("無裝潢推估")).toBeTruthy();
    expect(screen.getByText("591 列表掃描")).toBeTruthy();
    expect(screen.getByText("家具推論")).toBeTruthy();
    // 591 與家具推論都是 40 小時前
    expect(screen.getAllByText("40 小時前")).toHaveLength(2);
    // 會員今日新增 1
    expect(screen.getByText("今日 +1")).toBeTruthy();
  });

  test("清單下方用小字寫出各組門檻", async () => {
    loadDashboard.mockResolvedValue(DATA);

    render(<AdminDashboardPage />);
    await screen.findByText("591 列表掃描");

    // 小字由回應實際的門檻分組產生，不是寫死的清單。
    expect(screen.getByText("注意／過期門檻")).toBeTruthy();
    expect(
      screen.getByText("24／36 小時：591 列表掃描、家具推論")
    ).toBeTruthy();
    expect(screen.getByText("72／168 小時：裝潢等級")).toBeTruthy();
  });

  test("狀態只用文字與徽章呈現，沒有圓點也沒有 tooltip", async () => {
    loadDashboard.mockResolvedValue(DATA);

    const { container } = render(<AdminDashboardPage />);
    await screen.findByText("591 列表掃描");

    // 舊版在每列前面放了 h-2 w-2 的圓點，已移除。
    expect(container.querySelectorAll(".rounded-full.h-2.w-2")).toHaveLength(0);
    // 也不再使用 tooltip（原生 title 或自訂氣泡都沒有）。
    expect(container.querySelectorAll('[role="tooltip"]')).toHaveLength(0);
    expect(container.querySelectorAll("[title]")).toHaveLength(0);
    expect(screen.getAllByText("過期")).toHaveLength(2);
  });

  test("同步鏈過期時整條鏈都會顯示警示與門檻", async () => {
    loadDashboard.mockResolvedValue(DATA);

    render(<AdminDashboardPage />);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("591 列表掃描 已 40 小時未更新");
    expect(alert.textContent).toContain("家具推論 已 40 小時未更新");
    expect(alert.textContent).toContain("門檻 36 小時");
  });

  test("全部正常時不顯示警示", async () => {
    loadDashboard.mockResolvedValue(allOk());

    render(<AdminDashboardPage />);

    await screen.findByText("11,847");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  test("載入失敗時顯示錯誤與重試，重試成功後顯示資料", async () => {
    loadDashboard.mockRejectedValueOnce(new Error("無法連線到後端"));
    loadDashboard.mockResolvedValueOnce(DATA);

    render(<AdminDashboardPage />);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("無法連線到後端");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "重試" }));

    expect(await screen.findByText("11,847")).toBeTruthy();
    await waitFor(() =>
      expect(screen.queryByText("無法連線到後端")).toBeNull()
    );
    expect(loadDashboard).toHaveBeenCalledTimes(2);
  });
});

  test("顯示近 30 天趨勢", async () => {
    loadDashboard.mockResolvedValue(DATA);

    render(<AdminDashboardPage />);

    expect(await screen.findByText("近 30 天")).toBeTruthy();
    // 兩張圖的圖例合計（房源新增 12、下架 3）。
    expect(screen.getByText(/新增：12/)).toBeTruthy();
    expect(screen.getByText(/下架：3/)).toBeTruthy();
    expect(screen.getByText(/新會員：1/)).toBeTruthy();
    expect(loadTrends).toHaveBeenCalledWith(30);
  });

  test("切換區間會重新抓趨勢", async () => {
    loadDashboard.mockResolvedValue(DATA);

    render(<AdminDashboardPage />);
    await screen.findByText("近 30 天");

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "7 天" }));

    await waitFor(() => expect(loadTrends).toHaveBeenCalledWith(7));
    expect(await screen.findByText("近 7 天")).toBeTruthy();
  });

  test("趨勢載入失敗時顯示錯誤，儀表板其他內容仍在", async () => {
    loadDashboard.mockResolvedValue(DATA);
    loadTrends.mockRejectedValue(new Error("趨勢查詢逾時"));

    render(<AdminDashboardPage />);

    const alerts = await screen.findAllByRole("alert");
    expect(alerts.some((node) => node.textContent?.includes("趨勢查詢逾時"))).toBe(
      true
    );
    expect(screen.getByText("11,847")).toBeTruthy();
  });

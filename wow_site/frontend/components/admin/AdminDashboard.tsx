"use client";

import { useCallback, useEffect, useState } from "react";

import { FreshnessList } from "@/components/admin/FreshnessList";
import { QualityTable } from "@/components/admin/QualityTable";
import { StatCard } from "@/components/admin/StatCard";
import { TrendChart } from "@/components/admin/TrendChart";
import {
  fetchDashboard,
  fetchTrends,
  formatBytes,
  formatNumber,
  formatTimestamp,
  landlordStatusLabel,
  staleAlerts,
  type AdminDashboardData,
  type AdminTrends,
} from "@/lib/admin-dashboard";

/**
 * 系統儀表板。
 *
 * 資料全部即時查詢（後端約 0.2 秒），所以不做快取層。更新時機只有兩個：
 * 進頁面時、以及使用者按「重新整理」或切回這個分頁時——**不做定時輪詢**，
 * 後台開著一整天不該每分鐘打一次資料庫。
 */
export function AdminDashboard() {
  const [data, setData] = useState<AdminDashboardData | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const [trendDays, setTrendDays] = useState(30);
  const [trends, setTrends] = useState<AdminTrends | null>(null);
  const [trendError, setTrendError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const result = await fetchDashboard();
      setData(result);
      setError("");
    } catch (e) {
      // 401 由外層的 AdminGate 處理（會導回登入頁），這裡只顯示其他錯誤。
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  const loadTrends = useCallback(async (days: number) => {
    try {
      setTrends(await fetchTrends(days));
      setTrendError("");
    } catch (e) {
      setTrendError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    void loadTrends(trendDays);
  }, [loadTrends, trendDays]);

  useEffect(() => {
    function onFocus() {
      void load();
      void loadTrends(trendDays);
    }
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [load, loadTrends, trendDays]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
            儀表板
          </h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            {data
              ? `更新於 ${formatTimestamp(data.generated_at)}`
              : "系統與資料現況"}
          </p>
        </div>
        <button
          type="button"
          className="btn btn-ghost"
          onClick={() => {
            void load();
            void loadTrends(trendDays);
          }}
          disabled={loading}
        >
          {loading ? "更新中…" : "重新整理"}
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="flex flex-wrap items-center gap-3 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-500/10 dark:text-rose-300"
        >
          <span>{error}</span>
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() => void load()}
          >
            重試
          </button>
        </div>
      )}

      {!data && loading && (
        <p
          className="text-sm text-slate-500 dark:text-slate-400"
          role="status"
          aria-live="polite"
        >
          載入統計資料…
        </p>
      )}

      {data && (
        <DashboardBody
          data={data}
          trends={trends}
          trendDays={trendDays}
          trendError={trendError}
          onTrendDaysChange={setTrendDays}
        />
      )}
    </div>
  );
}

function DashboardBody({
  data,
  trends,
  trendDays,
  trendError,
  onTrendDaysChange,
}: {
  data: AdminDashboardData;
  trends: AdminTrends | null;
  trendDays: number;
  trendError: string;
  onTrendDaysChange: (days: number) => void;
}) {
  const alerts = staleAlerts(data.freshness);
  const { listings, members, landlord, system } = data;
  const landlordTotal = Object.values(landlord.by_status).reduce(
    (sum, count) => sum + count,
    0
  );

  return (
    <>
      {alerts.length > 0 && (
        <div
          role="alert"
          className="space-y-1 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-800 dark:bg-rose-500/10 dark:text-rose-300"
        >
          {alerts.map((item) => (
            <p key={item.key}>
              ⚠{" "}
              {item.age_hours === null
                ? `${item.label} 從未執行`
                : `${item.label} 已 ${Math.floor(item.age_hours)} 小時未更新`}
              （門檻 {item.stale_hours} 小時）
            </p>
          ))}
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <StatCard
          label="上架中"
          value={formatNumber(listings.active)}
          hint={`總計 ${formatNumber(listings.total)}`}
        />
        <StatCard
          label="今日新增"
          value={formatNumber(listings.new_today)}
          hint={`7 日內 ${formatNumber(listings.new_7d)}`}
        />
        <StatCard
          label="今日下架"
          value={formatNumber(listings.delisted_today)}
        />
        <StatCard
          label="會員"
          value={formatNumber(members.users)}
          hint={`今日 +${formatNumber(members.users_today)}`}
        />
        <StatCard
          label="有效登入"
          value={formatNumber(members.sessions)}
          hint={`7 日活躍 ${formatNumber(members.active_7d)}`}
        />
        <StatCard
          label="房東刊登"
          value={formatNumber(landlordTotal)}
          hint={Object.entries(landlord.by_status)
            .map(([status, count]) => `${landlordStatusLabel(status)} ${count}`)
            .join("、")}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className="card p-4 sm:p-5">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            資料新鮮度
          </h2>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
            批次流程最後一次寫入資料的時間
          </p>
          <div className="mt-2">
            <FreshnessList items={data.freshness} />
          </div>
        </section>

        <section className="card p-4 sm:p-5">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            資料品質
          </h2>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
            上架中 {formatNumber(listings.active)} 筆中缺少各項資料的數量
          </p>
          <div className="mt-2">
            <QualityTable items={data.quality} total={listings.active} />
          </div>
        </section>
      </div>

      <section className="card space-y-4 p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            近 {trendDays} 天
          </h2>
          <div className="flex items-center gap-1" role="group" aria-label="趨勢區間">
            {[7, 30, 90].map((days) => (
              <button
                key={days}
                type="button"
                aria-pressed={trendDays === days}
                className={
                  trendDays === days
                    ? "rounded-md bg-emerald-600 px-2 py-1 text-xs text-white"
                    : "rounded-md px-2 py-1 text-xs text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/10"
                }
                onClick={() => onTrendDaysChange(days)}
              >
                {days} 天
              </button>
            ))}
          </div>
        </div>

        {trendError && (
          <p role="alert" className="text-sm text-rose-600 dark:text-rose-400">
            {trendError}
          </p>
        )}

        {!trends && !trendError && (
          <p className="text-sm text-slate-500 dark:text-slate-400" role="status">
            載入趨勢…
          </p>
        )}

        {trends && (
          <div className="grid gap-6 lg:grid-cols-2">
            <TrendChart
              title="房源"
              dates={trends.new_listings.map((point) => point.date)}
              series={[
                {
                  label: "新增",
                  color: "stroke-emerald-600",
                  values: trends.new_listings.map((point) => point.count),
                },
                {
                  label: "下架",
                  color: "stroke-rose-500",
                  values: trends.delisted.map((point) => point.count),
                },
              ]}
            />
            <TrendChart
              title="會員"
              dates={trends.new_users.map((point) => point.date)}
              series={[
                {
                  label: "新會員",
                  color: "stroke-emerald-600",
                  values: trends.new_users.map((point) => point.count),
                },
                {
                  label: "登入",
                  color: "stroke-sky-500",
                  values: trends.logins.map((point) => point.count),
                },
              ]}
            />
          </div>
        )}

        <p className="text-xs text-slate-400">
          下架時間是「同步判定下架」的時間，不是房東撤掉的時間。
        </p>
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className="card p-4 sm:p-5">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            使用量
          </h2>
          <dl className="mt-2 grid grid-cols-2 gap-y-2 text-sm">
            <dt className="text-slate-500 dark:text-slate-400">收藏</dt>
            <dd className="text-right tabular-nums text-slate-900 dark:text-slate-100">
              {formatNumber(members.favorites)}
            </dd>
            <dt className="text-slate-500 dark:text-slate-400">AI 對話</dt>
            <dd className="text-right tabular-nums text-slate-900 dark:text-slate-100">
              {formatNumber(members.conversations)}
            </dd>
            <dt className="text-slate-500 dark:text-slate-400">有效登入數</dt>
            <dd className="text-right tabular-nums text-slate-900 dark:text-slate-100">
              {formatNumber(members.sessions)}
            </dd>
          </dl>
        </section>

        <section className="card p-4 sm:p-5">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            系統
          </h2>
          <dl className="mt-2 grid grid-cols-2 gap-y-2 text-sm">
            <dt className="text-slate-500 dark:text-slate-400">資料庫大小</dt>
            <dd className="text-right tabular-nums text-slate-900 dark:text-slate-100">
              {formatBytes(system.db_size_bytes)}
            </dd>
            <dt className="text-slate-500 dark:text-slate-400">Alembic</dt>
            <dd
              className={`text-right tabular-nums ${
                system.alembic_in_sync
                  ? "text-slate-900 dark:text-slate-100"
                  : "text-rose-600 dark:text-rose-400"
              }`}
            >
              {system.alembic_current ?? "（讀不到）"}
              {system.alembic_in_sync ? "" : ` / 程式 ${system.alembic_head ?? "?"}`}
            </dd>
            <dt className="text-slate-500 dark:text-slate-400">後端版本</dt>
            <dd className="text-right tabular-nums text-slate-900 dark:text-slate-100">
              {system.app_version}
            </dd>
            <dt className="text-slate-500 dark:text-slate-400">環境</dt>
            <dd className="text-right text-slate-900 dark:text-slate-100">
              {system.environment}
            </dd>
          </dl>
          {!system.alembic_in_sync && (
            <p className="mt-2 text-xs text-rose-600 dark:text-rose-400">
              資料庫版本與程式碼的 migration 不一致，請確認部署是否完成。
            </p>
          )}
        </section>
      </div>
    </>
  );
}

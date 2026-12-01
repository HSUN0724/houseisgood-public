"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type Status = "pending" | "running" | "done" | "failed";
type Part = { status: Status; tier: "basic" | "standard" | "premium" | null; confirmed: boolean; evidence: { url: string }[] };
type Result = { enabled: boolean; equipment_status: Status; renovation: Part; bathroom: Part };
const statusLabels = { pending: "待分析", running: "分析中", done: "已完成", failed: "分析失敗" };
const tierLabels = { basic: "簡易裝潢", standard: "中等裝潢", premium: "高階裝潢" };

export function LandlordEnvironmentAnalysis({ houseId, enabled, equipmentStatus }: { houseId: number; enabled: boolean; equipmentStatus: Status }) {
  const [data, setData] = useState<Result | null>(null);
  const [notice, setNotice] = useState("");
  useEffect(() => {
    setData(null); setNotice("");
    if (!enabled) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let controller: AbortController | undefined;
    const start = Date.now();
    async function load() {
      controller = new AbortController();
      const timeout = setTimeout(() => controller?.abort(), 15000);
      try {
        const result = await api<Result>(`/api/landlord/listings/${houseId}/environment-analysis`, { signal: controller.signal });
        if (cancelled) return;
        setData(result);
        if ([result.equipment_status, result.renovation.status, result.bathroom.status].some((status) => status === "pending" || status === "running")) {
          if (result.enabled && Date.now() - start < 120000) timer = setTimeout(load, 2500);
          else setNotice("分析尚未完成，可稍後再次查看；設備仍可先手動確認。");
        }
      } catch {
        if (!cancelled) setNotice("暫時無法讀取居住環境分析，設備仍可先手動確認。");
      } finally { clearTimeout(timeout); }
    }
    void load();
    return () => { cancelled = true; controller?.abort(); if (timer) clearTimeout(timer); };
  }, [houseId, enabled]);
  const statuses = [data?.renovation.status ?? "pending", data?.bathroom.status ?? "pending"];
  const environmentStatus: Status = statuses.includes("running") ? "running" : statuses.includes("pending") ? "pending" : statuses.includes("failed") ? "failed" : "done";
  function badge(status: Status) {
    return <span className={`rounded-full px-2.5 py-1 text-xs ${status === "failed" ? "bg-red-50 text-red-800" : status === "done" ? "bg-emerald-50 text-forest" : "bg-stone-100 text-slate-600"}`}>{statusLabels[status]}</span>;
  }
  return <section aria-label="AI 照片分析" className="space-y-3">
    <h3 className="font-semibold">AI 照片分析</h3>
    <div className="grid gap-3 sm:grid-cols-2">
      <div className="rounded-xl border border-forest/10 bg-white p-4 dark:border-night-border dark:bg-night-soft"><div className="flex flex-wrap items-center justify-between gap-2"><h4 className="font-medium">🛋️ 家具設備辨識</h4>{badge(data?.equipment_status ?? equipmentStatus)}</div><p className="mt-3 text-xs leading-6 text-slate-500">核對下方設備，保留正確項目或手動補充，再儲存確認結果。</p></div>
      <div className="rounded-xl border border-forest/10 bg-white p-4 dark:border-night-border dark:bg-night-soft"><div className="flex flex-wrap items-center justify-between gap-2"><h4 className="font-medium">🏡 居住環境分析</h4>{badge(environmentStatus)}</div>
        <dl className="mt-3 space-y-2 text-sm"><div><dt className="inline text-slate-500">裝潢： </dt><dd className="inline">{data?.renovation.status === "done" && data.renovation.tier ? tierLabels[data.renovation.tier] : "未確認"}</dd></div><div><dt className="inline text-slate-500">乾濕分離： </dt><dd className="inline">{data?.bathroom.status === "done" && data.bathroom.confirmed ? "照片有乾濕分離證據" : "未確認"}</dd></div></dl>
        {!!data?.bathroom.evidence.length && <div className="mt-3 grid grid-cols-2 gap-2">{data.bathroom.evidence.map((image) => <a key={image.url} href={image.url} target="_blank" rel="noreferrer" aria-label="查看乾濕分離照片證據"><img src={image.url} alt="乾濕分離照片證據" className="aspect-[4/3] w-full rounded-lg bg-stone-100 object-contain" /></a>)}</div>}
        <p className="mt-3 text-xs leading-6 text-slate-500">{enabled ? "依照片推估供參考；未確認不代表實際沒有，請以現場狀況為準。" : "居住環境分析尚未開放，不影響設備確認。"}</p>
      </div>
    </div>
    {notice && <p role="status" className="text-xs leading-6 text-slate-500">{notice}</p>}
  </section>;
}

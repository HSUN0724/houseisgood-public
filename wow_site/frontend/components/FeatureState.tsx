import type { FeatureState as FeatureStateValue } from "@/lib/compare-model";

const STYLES: Record<FeatureStateValue, string> = {
  yes: "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300",
  no: "bg-slate-100 text-slate-500 dark:bg-white/10 dark:text-slate-400",
  unknown: "bg-slate-100 text-slate-500 dark:bg-white/10 dark:text-slate-400",
  review:
    "bg-amber-50 text-amber-800 ring-1 ring-amber-200 dark:bg-amber-500/10 dark:text-amber-200 dark:ring-amber-500/30",
};

const LABELS: Record<FeatureStateValue, string> = {
  yes: "有",
  no: "無",
  unknown: "未知",
  review: "待確認",
};

export function FeatureState({
  state,
  source,
  children,
}: {
  state: FeatureStateValue;
  source?: string;
  children?: React.ReactNode;
}) {
  return (
    <span className={`badge ${STYLES[state]}`} title={source ? `來源：${source}` : undefined}>
      {children ?? LABELS[state]}
      {source && <span className="sr-only">，來源：{source}</span>}
    </span>
  );
}

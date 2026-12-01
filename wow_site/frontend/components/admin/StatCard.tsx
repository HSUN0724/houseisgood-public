/**
 * 儀表板上方的一個數字卡。
 *
 * 只放「標籤＋數字＋一句補充」，不放趨勢圖：趨勢要另外算區間，這一版先不做。
 */
export function StatCard({
  label,
  value,
  hint,
  tone = "default",
}: {
  label: string;
  value: string;
  hint?: string;
  tone?: "default" | "alert";
}) {
  return (
    <div className="card p-4">
      <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
        {label}
      </p>
      <p
        className={`mt-1 text-2xl font-bold tabular-nums ${
          tone === "alert"
            ? "text-rose-600 dark:text-rose-400"
            : "text-slate-900 dark:text-slate-100"
        }`}
      >
        {value}
      </p>
      {hint ? (
        <p className="mt-0.5 text-xs text-slate-400 dark:text-slate-500">
          {hint}
        </p>
      ) : null}
    </div>
  );
}

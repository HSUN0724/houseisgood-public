import Link from "next/link";

function HeartIcon({ filled }: { filled: boolean }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill={filled ? "currentColor" : "none"}
      stroke="currentColor"
      strokeWidth={1.8}
      className="h-4 w-4 shrink-0"
      aria-hidden="true"
    >
      <path
        d="M12 20s-7-4.35-7-9a4 4 0 0 1 7-2.65A4 4 0 0 1 19 11c0 4.65-7 9-7 9Z"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function PlusIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      className="h-4 w-4 shrink-0"
      aria-hidden="true"
    >
      <path d="M12 5v14M5 12h14" strokeLinecap="round" />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2.2}
      className="h-4 w-4 shrink-0"
      aria-hidden="true"
    >
      <path d="m5 12 4 4L19 6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function ExternalIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      className="h-4 w-4 shrink-0"
      aria-hidden="true"
    >
      <path
        d="M14 3h7v7M21 3l-9 9M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function FavoriteButton({
  saved,
  disabled = false,
  onClick,
  className = "",
  compact = false,
}: {
  saved: boolean;
  disabled?: boolean;
  onClick: () => void;
  className?: string;
  compact?: boolean;
}) {
  const tone = saved
    ? "border-emerald-200 bg-emerald-50 text-emerald-800 hover:bg-emerald-100 dark:border-emerald-500/30 dark:bg-emerald-500/15 dark:text-emerald-300 dark:hover:bg-emerald-500/25"
    : "btn-ghost";
  const label = saved ? "已收藏" : "收藏";

  if (compact) {
    return (
      <button
        type="button"
        className={`btn ${tone} h-12 min-w-12 flex-col gap-0.5 px-2 py-1 text-[11px] ${className}`}
        aria-pressed={saved}
        aria-label={saved ? "已收藏，點擊移除收藏" : "收藏這間房屋"}
        disabled={disabled}
        title={disabled ? "已下架的刊登無法加入收藏" : undefined}
        onClick={onClick}
      >
        <HeartIcon filled={saved} />
        <span>{label}</span>
      </button>
    );
  }

  return (
    <button
      type="button"
      className={`btn ${tone} ${className}`}
      aria-pressed={saved}
      disabled={disabled}
      title={disabled ? "已下架的刊登無法加入收藏" : undefined}
      onClick={onClick}
    >
      <HeartIcon filled={saved} />
      <span>{label}</span>
    </button>
  );
}

export function CompareButton({
  inCompare,
  disabled = false,
  onClick,
  className = "",
  compact = false,
}: {
  inCompare: boolean;
  disabled?: boolean;
  onClick: () => void;
  className?: string;
  compact?: boolean;
}) {
  const label = inCompare ? "已加入比較" : "加入比較";
  const compactLabel = inCompare ? "已比較" : "比較";

  if (compact) {
    return (
      <button
        type="button"
        className={`btn ${inCompare ? "btn-soft" : "btn-ghost"} h-12 min-w-12 flex-col gap-0.5 px-2 py-1 text-[11px] ${className}`}
        aria-pressed={inCompare}
        aria-label={inCompare ? "已加入比較，點擊移除" : "加入比較"}
        disabled={disabled}
        title={disabled ? "已下架的刊登無法加入比較" : undefined}
        onClick={onClick}
      >
        {inCompare ? <CheckIcon /> : <PlusIcon />}
        <span>{compactLabel}</span>
      </button>
    );
  }

  return (
    <button
      type="button"
      className={`btn ${inCompare ? "btn-soft" : "btn-ghost"} ${className}`}
      aria-pressed={inCompare}
      aria-label={inCompare ? "已加入比較，點擊移除" : "加入比較"}
      disabled={disabled}
      title={disabled ? "已下架的刊登無法加入比較" : undefined}
      onClick={onClick}
    >
      {inCompare ? <CheckIcon /> : <PlusIcon />}
      <span>{label}</span>
    </button>
  );
}

export function CompareLink({
  count,
  className = "",
}: {
  count: number;
  className?: string;
}) {
  if (count === 0) return null;
  return (
    <Link
      href="/compare"
      className={`text-sm font-medium text-emerald-700 underline-offset-4 hover:underline dark:text-emerald-400 ${className}`}
    >
      前往比較（{count}）
    </Link>
  );
}

export function SourceLink({
  href,
  className = "",
  compact = false,
  variant = "primary",
  label = "查看 591 原始刊登",
}: {
  href: string | null;
  className?: string;
  compact?: boolean;
  variant?: "primary" | "soft";
  label?: string;
}) {
  if (!href) return null;
  const tone = variant === "soft" ? "btn-soft" : "btn-primary";

  if (compact) {
    return (
      <a
        href={href}
        target="_blank"
        rel="noreferrer"
        className={`btn ${tone} h-12 min-w-14 flex-col gap-0.5 px-2 py-1 text-[11px] ${className}`}
        aria-label="開啟 591 原始刊登"
      >
        <ExternalIcon />
        <span>591</span>
      </a>
    );
  }

  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      className={`btn ${tone} ${className}`}
    >
      <span>{label}</span>
      <ExternalIcon />
    </a>
  );
}

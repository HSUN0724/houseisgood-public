import Link from "next/link";

export function LoginGate({ message, headingLevel = 1 }: { message: string; headingLevel?: 1 | 2 }) {
  const Heading = headingLevel === 1 ? "h1" : "h2";
  return (
    <div className="card mx-auto max-w-md p-8 text-center">
      <div className="mx-auto mb-4 flex h-11 w-11 items-center justify-center rounded-full bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300">
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth={1.8}
          className="h-5 w-5"
          aria-hidden="true"
        >
          <rect x="4" y="10" width="16" height="10" rx="2" />
          <path d="M8 10V7a4 4 0 0 1 8 0v3" strokeLinecap="round" />
        </svg>
      </div>
      <Heading className="text-lg font-semibold tracking-tight text-slate-900 dark:text-slate-100">請先登入</Heading>
      <p className="mt-2 text-sm leading-6 text-slate-500 dark:text-slate-400">{message}</p>
      <Link href="/login" className="btn btn-primary mt-5 w-full">
        登入
      </Link>
      <p className="mt-3 text-xs text-slate-400 dark:text-slate-400">
        還沒有帳號？
        <Link href="/register" className="font-medium text-emerald-700 hover:underline dark:text-emerald-400">
          免費註冊
        </Link>
      </p>
    </div>
  );
}

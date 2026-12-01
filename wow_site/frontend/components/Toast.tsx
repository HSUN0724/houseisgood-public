"use client";

import { useEffect, useState } from "react";

export function useToast(duration = 2600) {
  const [toast, setToast] = useState<{ message: string } | null>(null);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), duration);
    return () => window.clearTimeout(timer);
  }, [toast, duration]);

  return {
    toast: toast?.message ?? null,
    showToast: (message: string) => setToast({ message }),
  };
}

export function Toast({
  message,
  className = "bottom-6",
  variant = "default",
}: {
  message: string | null;
  className?: string;
  variant?: "default" | "brand";
}) {
  if (!message) return null;
  return (
    <div
      role="status"
      aria-live="polite"
      className={`pointer-events-none fixed inset-x-0 ${className} z-50 flex justify-center px-4`}
    >
      <p className={`rounded-full px-4 py-2 text-sm font-medium shadow-lg backdrop-blur ${variant === "brand" ? "border border-forest/15 bg-cream-card text-forest dark:bg-night-card dark:text-cream" : "bg-slate-900/95 text-white dark:bg-white/95 dark:text-slate-900"}`}>
        {message}
      </p>
    </div>
  );
}

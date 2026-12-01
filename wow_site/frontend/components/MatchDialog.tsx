"use client";

import { useEffect, useRef } from "react";
import { MatchDetails } from "@/components/MatchDetails";
import type { Card } from "@/lib/types";

export function MatchDialog({
  card,
  onClose,
}: {
  card: Card | null;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (card && !dialog.open) dialog.showModal();
    if (!card && dialog.open) dialog.close();
  }, [card]);

  return (
    <dialog
      ref={ref}
      aria-label="匹配詳情"
      onClose={onClose}
      onClick={(event) => {
        if (event.target === event.currentTarget) event.currentTarget.close();
      }}
      className="!m-auto w-[calc(100vw-2rem)] max-w-2xl bg-transparent p-0 backdrop:bg-slate-950/80 dark:backdrop:bg-black/85"
    >
      {card && (
        <div className="card max-h-[85vh] overflow-y-auto p-4 shadow-2xl sm:p-5">
          <div className="mb-3 flex items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                {card.title ?? `刊登 ${card.id}`}
              </h2>
              <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                {card.district} · ${card.rent.toLocaleString()} / 月
              </p>
            </div>
            <button
              type="button"
              className="btn btn-ghost h-9 w-9 shrink-0 px-0 py-0"
              aria-label="關閉匹配詳情"
              onClick={() => ref.current?.close()}
            >
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth={1.8}
                className="h-4 w-4"
                aria-hidden="true"
              >
                <path d="M6 6l12 12M18 6 6 18" strokeLinecap="round" />
              </svg>
            </button>
          </div>
          <MatchDetails card={card} />
        </div>
      )}
    </dialog>
  );
}

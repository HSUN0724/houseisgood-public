"use client";

import { useEffect, useRef } from "react";
import { ListingDetail } from "@/components/ListingDetail";

export function ListingDetailDialog({
  id,
  onClose,
}: {
  id: number | null;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (id !== null && !dialog.open) dialog.showModal();
    if (id === null && dialog.open) dialog.close();
  }, [id]);

  useEffect(() => {
    if (id === null) return;
    const { body, documentElement } = document;
    const previous = {
      htmlOverflow: documentElement.style.overflow,
      bodyOverflow: body.style.overflow,
      bodyPaddingRight: body.style.paddingRight,
    };
    const scrollbarWidth = window.innerWidth - documentElement.clientWidth;
    documentElement.style.overflow = "hidden";
    body.style.overflow = "hidden";
    if (scrollbarWidth > 0) body.style.paddingRight = `${scrollbarWidth}px`;
    return () => {
      documentElement.style.overflow = previous.htmlOverflow;
      body.style.overflow = previous.bodyOverflow;
      body.style.paddingRight = previous.bodyPaddingRight;
    };
  }, [id]);

  return (
    <dialog
      ref={ref}
      aria-label="房屋詳細資料"
      onClose={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget) event.currentTarget.close();
      }}
      className="!m-auto h-dvh max-h-none w-full max-w-none overflow-visible bg-transparent p-0 backdrop:bg-slate-950/80 sm:h-auto sm:max-h-[90vh] sm:w-[calc(100vw-2rem)] sm:max-w-6xl dark:backdrop:bg-black/85"
    >
      {id !== null && (
        <div className="card h-full overflow-hidden shadow-2xl sm:h-auto sm:max-h-[90vh]">
          <div className="h-full overflow-y-auto overscroll-contain px-4 pt-4 pb-28 sm:h-auto sm:max-h-[90vh] sm:px-6 sm:pt-6 sm:pb-6">
            <ListingDetail id={String(id)} onBack={onClose} />
          </div>
        </div>
      )}
    </dialog>
  );
}

"use client";

import { useEffect, useState } from "react";
import CatLoader from "@/components/CatLoader/CatLoader";

// 從 mount 起算，讓走路動畫至少跑完一輪（0.88s）；同時等頁面真的載完才收。
const MIN_DURATION = 1200;
const FADE_MS = 500;

export function SiteLoader() {
  const [phase, setPhase] = useState<"loading" | "fading" | "done">("loading");

  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const started = performance.now();
    let timer: number | undefined;

    const schedule = () => {
      timer = window.setTimeout(() => {
        setPhase("fading");
        timer = window.setTimeout(() => {
          setPhase("done");
          document.body.style.overflow = previousOverflow;
        }, FADE_MS);
      }, Math.max(0, MIN_DURATION - (performance.now() - started)));
    };

    const onLoad = () => schedule();

    if (document.readyState === "complete") schedule();
    else window.addEventListener("load", onLoad, { once: true });

    return () => {
      window.removeEventListener("load", onLoad);
      if (timer) window.clearTimeout(timer);
      document.body.style.overflow = previousOverflow;
    };
  }, []);

  if (phase === "done") return null;

  return (
    <div
      className={`fixed inset-0 z-[60] transition-opacity duration-500 ${
        phase === "fading" ? "pointer-events-none opacity-0" : "opacity-100"
      }`}
    >
      <CatLoader fullScreen />
    </div>
  );
}

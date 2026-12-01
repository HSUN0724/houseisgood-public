"use client";

import Link from "next/link";
import {
  forwardRef, useEffect, useLayoutEffect, useImperativeHandle, useRef, useState,
  type ReactNode,
} from "react";

import styles from "./AuthScene.module.css";

export type AuthSceneHandle = {
  /** 登入 API 成功後呼叫：開門、貓咪起身走進門，結束後才 resolve。 */
  playEntrance: () => Promise<void>;
  /** 帳密錯誤時呼叫：貓咪嚇一跳後回到待機，不阻擋表單。 */
  playError: () => void;
};
type Mode = "login" | "register" | "forgot-password" | "reset-password";
type Clip = "idle" | "error" | "success";

// 三段影片都已把貓與門合成回原場景圖，與 scene-idle.webp 逐像素對齊。
const ASSET = "/auth-scene/assets";
const SRC: Record<Clip, string> = {
  idle: `${ASSET}/cat-idle-opaque-tail.mp4`,
  error: `${ASSET}/cat-error.mp4`,
  success: `${ASSET}/cat-success-opaque-tail.mp4`,
};
const POSTER = `${ASSET}/scene-idle.webp`;
const SUCCESS_TIMEOUT_MS = 5000;   // 影片 2.2 秒；卡住時最多等這麼久就放行

function prefersReducedMotion() {
  return typeof window !== "undefined"
    && typeof window.matchMedia === "function"
    && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

async function start(video: HTMLVideoElement | null) {
  if (!video) return false;
  try {
    video.currentTime = 0;
    await video.play();
    // play() 成功不代表第一幀已繪製；新影片準備好後才切換，避免尾巴閃空白。
    if (typeof video.requestVideoFrameCallback === "function") {
      return await new Promise<boolean>((resolve) => {
        let callbackId: number;
        const timeout = window.setTimeout(() => {
          video.cancelVideoFrameCallback(callbackId);
          resolve(false);
        }, 1500);
        callbackId = video.requestVideoFrameCallback(() => {
          window.clearTimeout(timeout);
          resolve(true);
        });
      });
    }
    return true;
  } catch {
    return false;   // 自動播放被擋、檔案載入失敗：會員功能照常
  }
}

export const AuthScene = forwardRef<AuthSceneHandle, {
  mode: Mode;
  children: ReactNode;
}>(function AuthScene({ mode, children }, ref) {
  const videos = useRef<Record<Clip, HTMLVideoElement | null>>({ idle: null, error: null, success: null });
  const finish = useRef<(() => void) | null>(null);
  const busy = useRef<Clip | null>(null);
  const mounted = useRef(true);
  const board = useRef<HTMLDivElement>(null);
  const cameraFrom = useRef<DOMRect | null>(null);
  const cameraReady = useRef<Promise<void>>(Promise.resolve());
  const releaseCamera = useRef<(() => void) | null>(null);
  const [reduced, setReduced] = useState(true);   // 先畫靜態圖，掛載後才決定要不要播
  const [active, setActive] = useState<Clip | null>(null);
  const [entering, setEntering] = useState(false);

  useLayoutEffect(() => {
    if (!entering || !cameraFrom.current) return;
    const from = cameraFrom.current;
    const layers = Array.from(board.current?.querySelectorAll<HTMLElement>("[data-scene-layer]") ?? []);
    // 第一幀精確貼合原登入場景，不先切換成另一個尺寸的畫框。
    const animations = layers.flatMap((layer) => {
      const to = layer.getBoundingClientRect();
      if (!layer.animate || !to.width || !to.height) return [];
      return [layer.animate([
        { transformOrigin: "0 0", transform: `translate(${from.left - to.left}px, ${from.top - to.top}px) scale(${from.width / to.width}, ${from.height / to.height})` },
        { transformOrigin: "0 0", transform: "none" },
      ], { duration: 1400, easing: "cubic-bezier(.4,0,.2,1)" })];
    });
    const frame = board.current;
    if (frame?.animate) {
      const rect = frame.getBoundingClientRect();
      // 裁切範圍也從原手機視窗漸收至完整門景，避免一開始突然出現畫框。
      animations.push(frame.animate([
        { clipPath: `inset(${-rect.top}px ${-(window.innerWidth - rect.right)}px ${-(window.innerHeight - rect.bottom)}px ${-rect.left}px)` },
        { clipPath: "inset(0px)" },
      ], { duration: 1400, easing: "cubic-bezier(.4,0,.2,1)" }));
    }
    void Promise.allSettled(animations.map((animation) => animation.finished)).then(() => releaseCamera.current?.());
    return () => {
      animations.forEach((animation) => animation.cancel());
      releaseCamera.current?.();
    };
  }, [entering]);

  useEffect(() => {
    mounted.current = true;
    setReduced(prefersReducedMotion());
    return () => { mounted.current = false; };
  }, []);

  useEffect(() => {
    if (reduced) return;
    // 影片節點此時才掛上；待機影片能播才把靜態圖換掉。
    void start(videos.current.idle).then((ok) => { if (ok && mounted.current) setActive((c) => c ?? "idle"); });
    const all = videos.current;
    return () => {
      Object.values(all).forEach((v) => v?.pause());
      finish.current?.();
    };
  }, [reduced]);

  function backToIdle() {
    busy.current = null;
    void start(videos.current.idle).then((ok) => {
      if (mounted.current && busy.current === null) setActive(ok ? "idle" : null);
    });
  }

  useImperativeHandle(ref, () => ({
    playError() {
      if (reduced || busy.current === "success") return;
      const clip = videos.current.error;
      if (!clip) return;
      videos.current.error?.pause();
      busy.current = "error";
      clip.onended = () => { if (busy.current === "error") backToIdle(); };
      void start(clip).then((ok) => {
        if (!mounted.current || busy.current !== "error") return;
        if (!ok) { busy.current = null; return; }
        setActive("error");
        videos.current.idle?.pause();
      });
    },

    async playEntrance() {
      // 只由登入 API 成功的分支呼叫；動畫不會模擬登入成功。
      if (reduced || prefersReducedMotion()) return;
      const clip = videos.current.success;
      if (!clip) return;
      busy.current = "success";
      if (window.matchMedia("(max-width: 900px)").matches) {
        cameraFrom.current = board.current?.querySelector("[data-scene-layer]")?.getBoundingClientRect() ?? null;
        if (cameraFrom.current) cameraReady.current = new Promise<void>((resolve) => { releaseCamera.current = resolve; });
      }
      setEntering(true);
      await new Promise<void>((resolve) => {
        let settled = false;
        const guard = window.setTimeout(done, SUCCESS_TIMEOUT_MS);
        function done() {
          if (settled) return;
          settled = true;
          window.clearTimeout(guard);
          finish.current = null;
          resolve();
        }
        finish.current = done;
        clip.onended = done;
        // 先完成鏡頭靠近，再播放開門，避免滿版與影片同時突然切換。
        void cameraReady.current.then(() => {
          if (settled || !mounted.current) return false;
          return start(clip);
        }).then((ok) => {
          if (settled || !mounted.current) return;
          if (!ok) { done(); return; }
          setActive("success");
          videos.current.idle?.pause();
          videos.current.error?.pause();
        });
      });
    },
  }), [reduced]);

  return (
    <section data-auth-scene data-auth-entering={entering || undefined} className={styles.scene} aria-label="WOW 挖屋會員中心">
      <div ref={board} className={`${styles.board} ${entering ? styles.entering : ""}`}>
        <img data-scene-layer className={styles.art} src={POSTER}
          alt="WOW 挖屋，綠門前等候的黑白貓咪" width={1536} height={1024} decoding="async" />
        {/* 影片含有原始表單，只顯示門與完整貓咪範圍，右側改用乾淨場景。 */}
        <img data-scene-layer className={`${styles.art} ${styles.cleanScene}`} src={`${ASSET}/scene-clean.png`}
          alt="" aria-hidden="true" width={1536} height={1024} />
        {!reduced && (Object.keys(SRC) as Clip[]).map((clip) => (
          <video key={clip} ref={(el) => { videos.current[clip] = el; }}
            data-clip={clip} data-scene-layer
            className={`${styles.clip} ${active === clip ? styles.on : ""}`}
            src={SRC[clip]} muted playsInline preload="auto" loop={clip === "idle"}
            onError={() => {
              // 成功影片載入失敗時立即放行；其他影片退回靜態背景。
              if (clip === "success" && busy.current === "success") finish.current?.();
              else if (clip === "error" && busy.current === "error") backToIdle();
              else if (clip === "idle") setActive((current) => current === "idle" ? null : current);
            }}
            disablePictureInPicture aria-hidden="true" tabIndex={-1} />
        ))}
        <img data-scene-layer className={`${styles.art} ${styles.headerRepair}`} src={`${ASSET}/scene-header-natural.png`}
          alt="" aria-hidden="true" width={1536} height={1024} />
        <nav className={styles.nav} aria-label="會員頁導覽">
          <Link className={styles.brand} href="/" aria-label="WOW 挖屋首頁">
            <img src={`${ASSET}/wow-logo-original.jpg`} alt="WOW 挖屋 Logo" width={1254} height={1254} />
          </Link>
          {!entering && <div className={styles.navLinks}>
          <Link href="/search">找房</Link>
          <Link href="/compare">比較</Link>
          <Link href="/favorites">收藏</Link>
          <Link href="/assistant">AI 小助手</Link>
          </div>}
        </nav>
        {!entering && <div className={styles.panel}>
          <div className={styles.tabs}>
            <Link href="/login" aria-current={mode === "login" ? "page" : undefined}>登入</Link>
            <Link href="/register" aria-current={mode === "register" ? "page" : undefined}>註冊</Link>
          </div>
          {children}
        </div>}
      </div>
      {!entering && <p className={styles.status} role="status">打開門，找到你的理想住所。</p>}
    </section>
  );
});

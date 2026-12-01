"use client";

import Link from "next/link";
import Image from "next/image";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { FormEvent, PointerEvent as ReactPointerEvent } from "react";
import { AssistantMarkdown } from "@/components/AssistantMarkdown";
import { useAssistantConversation } from "@/components/AssistantConversationProvider";
import { ListingCard } from "@/components/ListingCard";
import { ListingDetailDialog } from "@/components/ListingDetailDialog";
import { useSearchCriteria } from "@/components/SearchProvider";
import { api, apiStream } from "@/lib/api";
import {
  clampBottom,
  clampLeft,
  DEFAULT_DOCK,
  dragLayout,
  DRAG_THRESHOLD,
  loadDock,
  saveDock,
  sideFor,
  verticalLayout,
  visibleViewport,
  type ChatDock,
  type Viewport,
} from "@/lib/floating-position";
import { hasActiveCriteria } from "@/lib/search-criteria";
import type {
  AssistantEvent,
  Conversation,
  ConversationDetail,
  ConversationList,
  StoredMessage,
} from "@/lib/types";
import { useLoggedIn } from "@/lib/use-logged-in";

type CompactMessage = Pick<StoredMessage, "role" | "content" | "cards">;
type ChatButtonVariant = "walking" | "blinking";

const starters = ["幫我找大安區的套房", "推薦有電梯和冷氣的房屋"];
// 最後選版時只需在這裡切換 `walking` 或 `blinking`。
const CHAT_BUTTON_VARIANT: ChatButtonVariant = "blinking";
const FLOATING_ASSISTANT_LIGHT_SURFACE_CLASSES = "border border-emerald-200 bg-white shadow-lg shadow-emerald-900/15";
const FLOATING_ASSISTANT_DARK_SURFACE_CLASSES = "dark:border-emerald-400/80 dark:bg-night-card dark:shadow-emerald-500/25 dark:ring-2 dark:ring-emerald-400/20";
const PROMPT_DISMISSED_KEY = "floating-assistant-prompt-dismissed";

function ChatIcon({ open }: { open: boolean }) {
  return open ? (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} className="h-6 w-6" aria-hidden="true">
      <path d="m6 6 12 12M18 6 6 18" strokeLinecap="round" />
    </svg>
  ) : (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.9} className="h-7 w-7" aria-hidden="true">
      <path d="M20 11.5a8 8 0 0 1-8.5 8 9.4 9.4 0 0 1-3.7-.8L4 20l1.3-3.3A8 8 0 1 1 20 11.5Z" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M8.5 11.5h.01M12 11.5h.01M15.5 11.5h.01" strokeLinecap="round" strokeWidth={2.5} />
    </svg>
  );
}

function Spinner() {
  return (
    <span className="h-4 w-4 animate-spin rounded-full border-2 border-emerald-600/20 border-t-emerald-600 dark:border-emerald-400/20 dark:border-t-emerald-400" aria-hidden="true" />
  );
}

function CatAvatar({ className }: { className: string }) {
  return (
    <Image
      src="/chat-cat-icon.png"
      alt=""
      width={256}
      height={256}
      className={className}
      // 圖片預設可被瀏覽器拖曳，會搶走按鈕的拖曳事件（pointercancel）。
      draggable={false}
      priority
    />
  );
}

function BlinkingCatAvatar({ className }: { className: string }) {
  return (
    <span className={`relative block ${className}`} aria-hidden="true">
      <CatAvatar className="h-full w-full object-contain" />
      <Image
        src="/chat-cat-blink-closed.png"
        alt=""
        width={256}
        height={256}
        draggable={false}
        className="cat-blink-closed absolute inset-0 h-full w-full object-contain"
        priority
      />
    </span>
  );
}

/** 登入、註冊等帳號頁面：不論是否登入都不顯示小助手。 */
const ACCOUNT_PATHS = ["/login", "/register", "/forgot-password", "/reset-password"];

/**
 * 未登入的訪客也看得到小助手（引導登入）的頁面。搜尋頁也算：首頁以外的頁面，
 * 導覽列左上角 Logo 連到的是搜尋頁，訪客常把它當成回首頁。
 */
const GUEST_PATHS = ["/", "/search"];

/**
 * 小助手出現在哪裡：帳號頁面與完整助手頁一律不出現；已登入時其餘頁面都出現，
 * 未登入只在首頁與搜尋頁出現。
 */
export function showsFloatingChat(pathname: string | null, loggedIn: boolean): boolean {
  if (!pathname || pathname === "/assistant") return false;
  if (ACCOUNT_PATHS.some((path) => pathname === path || pathname.startsWith(`${path}/`))) {
    return false;
  }
  return loggedIn || GUEST_PATHS.includes(pathname);
}

export function FloatingChat() {
  const pathname = usePathname();
  const floatingAssistantSurfaceClasses = `${FLOATING_ASSISTANT_LIGHT_SURFACE_CLASSES} ${FLOATING_ASSISTANT_DARK_SURFACE_CLASSES}`;
  const loggedIn = useLoggedIn();
  const searchCriteria = useSearchCriteria();
  const {
    activeConversationId,
    conversationChanged,
    revision,
    selectConversation,
  } = useAssistantConversation();
  const [previewLoggedIn, setPreviewLoggedIn] = useState(false);
  const [open, setOpen] = useState(false);
  const [promptDismissed, setPromptDismissed] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [conversationId, setConversationId] = useState<number | null>(null);
  const [messages, setMessages] = useState<CompactMessage[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [detailId, setDetailId] = useState<number | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const messagesContainerRef = useRef<HTMLDivElement>(null);
  const lastQuestionRef = useRef<HTMLDivElement>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const syncedRevisionRef = useRef(0);
  const locallyChangedConversationIdRef = useRef<number | null>(null);
  const conversationLoadRequestRef = useRef(0);
  const [lastQuestionIndex, setLastQuestionIndex] = useState<number | null>(null);
  // 拖曳中按鈕自由跟著游標（dragAt）；放開後水平貼到左側或右側，高度留在放開處。
  const [dock, setDock] = useState<ChatDock>(DEFAULT_DOCK);
  const [viewport, setViewport] = useState<Viewport | null>(null);
  const [dragAt, setDragAt] = useState<{ left: number; bottom: number } | null>(null);
  const launcherRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLElement>(null);
  const bubbleRef = useRef<HTMLButtonElement>(null);
  const dragRef = useRef<{
    x: number;
    y: number;
    originLeft: number;
    originBottom: number;
    moved: boolean;
    fromLauncher: boolean;
    /** 對話視窗與泡泡的寬度，拖曳開始時量一次，用來讓它們跟著按鈕時不超出畫面。 */
    widths: { panel: number; bubble: number };
  } | null>(null);
  // 滑鼠拖曳放開後瀏覽器會再送一次 click，要擋掉，免得拖完順便開關視窗。
  // 手指拖曳放開後則不會有 click，所以只擋「放開後短時間內」的那一下，而且下一次
  // 按下就清掉；否則記號會一直留著，吃掉使用者之後真正的點擊。
  const suppressClickUntilRef = useRef(0);

  const openConversation = useCallback(async (id: number) => {
    const requestId = ++conversationLoadRequestRef.current;
    setHistoryLoading(true);
    setError("");
    try {
      const data = await api<ConversationDetail>(`/api/conversations/${id}`);
      if (requestId !== conversationLoadRequestRef.current) return;
      setConversationId(data.id);
      selectConversation(data.id);
      setLastQuestionIndex(null);
      setMessages(data.messages.map(({ role, content, cards }) => ({ role, content, cards })));
      setShowHistory(false);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setHistoryLoading(false);
    }
  }, [selectConversation]);

  const refreshHistory = useCallback(async (openLatest: boolean) => {
    const loadRequestAtStart = conversationLoadRequestRef.current;
    setHistoryLoading(true);
    try {
      const data = await api<ConversationList>("/api/conversations");
      setConversations(data.items);
      if (!openLatest || loadRequestAtStart !== conversationLoadRequestRef.current) return;
      const target = typeof activeConversationId === "number" && data.items.some((item) => item.id === activeConversationId)
        ? activeConversationId
        : activeConversationId === null
          ? undefined
          : data.items[0]?.id;
      if (target != null && target !== conversationId) await openConversation(target);
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setHistoryLoading(false);
    }
  }, [activeConversationId, conversationId, openConversation]);

  useEffect(() => {
    const current = visibleViewport();
    setViewport(current);
    const saved = loadDock();
    setDock(saved.bottom === null ? saved : { ...saved, bottom: clampBottom(saved.bottom, current.height) });
    // 視窗變矮時把按鈕拉回畫面內。
    const onResize = () => {
      const next = visibleViewport();
      setViewport(next);
      setDock((known) =>
        known.bottom === null ? known : { ...known, bottom: clampBottom(known.bottom, next.height) }
      );
    };
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  function startDrag(event: ReactPointerEvent<HTMLElement>, fromLauncher: boolean) {
    suppressClickUntilRef.current = 0;
    if (event.button !== 0 || !launcherRef.current) return;
    const rect = launcherRef.current.getBoundingClientRect();
    dragRef.current = {
      x: event.clientX,
      y: event.clientY,
      originLeft: rect.left,
      originBottom: visibleViewport().height - rect.bottom,
      moved: false,
      fromLauncher,
      widths: {
        panel: panelRef.current?.offsetWidth || 384,
        bubble: bubbleRef.current?.offsetWidth || 320,
      },
    };
    event.currentTarget.setPointerCapture?.(event.pointerId);
  }

  /** 跟著游標自由移動；還沒超過門檻（當成點擊）時回 null。 */
  function dragTo(event: ReactPointerEvent<HTMLElement>) {
    const drag = dragRef.current;
    if (!drag) return null;
    const dx = event.clientX - drag.x;
    const dy = event.clientY - drag.y;
    if (!drag.moved && Math.hypot(dx, dy) < DRAG_THRESHOLD) return null;
    drag.moved = true;
    const view = visibleViewport();
    return {
      left: clampLeft(drag.originLeft + dx, view.width),
      bottom: clampBottom(drag.originBottom - dy, view.height),
    };
  }

  function moveDrag(event: ReactPointerEvent<HTMLElement>) {
    const next = dragTo(event);
    if (next) setDragAt(next);
  }

  function endDrag(event: ReactPointerEvent<HTMLElement>) {
    const drag = dragRef.current;
    const at = dragTo(event);
    dragRef.current = null;
    setDragAt(null);
    if (!drag?.moved || !at) return;
    const next: ChatDock = { side: sideFor(at.left, visibleViewport().width), bottom: at.bottom };
    setDock(next);
    saveDock(next);
    if (drag.fromLauncher) suppressClickUntilRef.current = performance.now() + 500;
  }

  // 標題列上的按鈕（選單、返回）照常點，其他地方按住才拖。
  function startHeaderDrag(event: ReactPointerEvent<HTMLElement>) {
    if ((event.target as Element).closest("button, a, input, [role='menu']")) return;
    startDrag(event, false);
  }

  const dragging = dragAt !== null;
  const side = dock.side;
  // 原本寫死的 right-4 sm:right-6，改成依停靠側切換。
  const sideClasses = side === "left" ? "left-4 sm:left-6" : "right-4 sm:right-6";
  // 貓咪按鈕停靠時貼齊畫面邊緣（四角維持圓角）。
  const launcherSideClasses = side === "left" ? "left-0" : "right-0";
  // 提示泡泡固定離邊緣 16px，小尖角（left／right-2）才會對準貼邊按鈕的中心。
  const bubbleSideClasses = side === "left" ? "left-4" : "right-4";
  // 拖過才有自訂高度；沒拖過沿用原本貼底部的 class。
  const vertical =
    dock.bottom !== null && viewport ? verticalLayout(dock.bottom, viewport.height) : null;
  // 拖曳中：對話視窗與提示泡泡跟著按鈕走，即時決定開在哪一側、上方或下方。
  const follow =
    dragAt && viewport && dragRef.current
      ? dragLayout(dragAt, viewport, dragRef.current.widths)
      : null;
  const arrowSide = follow?.side ?? side;
  const arrowBelow = follow ? follow.below : Boolean(vertical?.below);

  useEffect(() => {
    if (process.env.NODE_ENV === "production") return;
    const preview = new URLSearchParams(window.location.search).get("chatPreview");
    setPreviewLoggedIn(preview === "logged-in");
  }, [pathname]);

  useEffect(() => {
    try {
      setPromptDismissed(window.localStorage.getItem(PROMPT_DISMISSED_KEY) === "1");
    } catch {
      // 無法讀取儲存空間時維持顯示提示。
    }
  }, []);

  // 元件掛在 layout，換頁不會卸載；進到完整助手頁時收起小視窗，離開後才不會自己又開著。
  useEffect(() => {
    if (pathname === "/assistant") {
      setOpen(false);
      setMenuOpen(false);
      setDetailId(null);
    }
  }, [pathname]);

  useEffect(() => {
    if (!open || (!loggedIn && !previewLoggedIn)) return;
    void refreshHistory(true);
  }, [loggedIn, open, previewLoggedIn, refreshHistory]);

  // The full-page assistant lives under the same provider. When it changes the
  // active conversation, load that saved conversation as soon as this widget is
  // visible again.
  useEffect(() => {
    if (pathname === "/assistant" || activeConversationId === undefined) return;
    if (activeConversationId === null) {
      setConversationId(null);
      setLastQuestionIndex(null);
      setMessages([]);
      syncedRevisionRef.current = revision;
      return;
    }
    if (locallyChangedConversationIdRef.current === activeConversationId) {
      locallyChangedConversationIdRef.current = null;
      syncedRevisionRef.current = revision;
      return;
    }
    if (activeConversationId !== conversationId || syncedRevisionRef.current !== revision) {
      syncedRevisionRef.current = revision;
      void openConversation(activeConversationId);
    }
  }, [activeConversationId, conversationId, openConversation, pathname, revision]);

  useEffect(() => {
    if (!open) return;
    inputRef.current?.focus();
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || detailId !== null) return;
      if (menuOpen) {
        setMenuOpen(false);
        return;
      }
      setOpen(false);
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [detailId, menuOpen, open]);

  useEffect(() => {
    if (!menuOpen) return;
    const closeOnOutsideClick = (event: PointerEvent) => {
      if (!menuRef.current?.contains(event.target as Node)) setMenuOpen(false);
    };
    window.addEventListener("pointerdown", closeOnOutsideClick);
    return () => window.removeEventListener("pointerdown", closeOnOutsideClick);
  }, [menuOpen]);

  useLayoutEffect(() => {
    if (!open) return;
    const container = messagesContainerRef.current;
    const question = lastQuestionRef.current;
    if (lastQuestionIndex !== null && container && question) {
      const containerTop = container.getBoundingClientRect().top;
      const questionTop = question.getBoundingClientRect().top;
      const paddingTop = Number.parseFloat(window.getComputedStyle(container).paddingTop) || 0;
      container.scrollTo?.({
        top: Math.max(0, container.scrollTop + questionTop - containerTop - paddingTop),
        behavior: "auto",
      });
      return;
    }
    bottomRef.current?.scrollIntoView?.({ behavior: "smooth", block: "nearest" });
  }, [lastQuestionIndex, loading, messages, open]);

  async function send(text: string) {
    const content = text.trim();
    if (!content || loading) return;

    const history = messages;
    conversationLoadRequestRef.current += 1;
    setLastQuestionIndex(history.length);
    setMessages([...history, { role: "user", content, cards: [] }]);
    setInput("");
    setError("");
    setStatus("正在準備回覆…");
    setLoading(true);
    let gotResult = false;

    try {
      await apiStream<AssistantEvent>(
        "/api/assistant/chat",
        {
          method: "POST",
          body: JSON.stringify({
            conversation_id: conversationId,
            message: content,
            ...(hasActiveCriteria(searchCriteria)
              ? { criteria: searchCriteria }
              : {}),
          }),
        },
        (event) => {
          if (event.type === "status") {
            setStatus(event.label);
            return;
          }
          if (event.type === "error") throw new Error(event.detail);
          gotResult = true;
          setConversationId(event.conversation_id);
          locallyChangedConversationIdRef.current = event.conversation_id;
          conversationChanged(event.conversation_id);
          setConversations((current) => [
            {
              id: event.conversation_id,
              title: event.title,
              updated_at: new Date().toISOString(),
            },
            ...current.filter((item) => item.id !== event.conversation_id),
          ]);
          setMessages([
            ...history,
            ...event.messages.map(({ role, content: messageContent, cards }) => ({
              role,
              content: messageContent,
              cards,
            })),
          ]);
        },
      );
      if (!gotResult) throw new Error("助手沒有回覆，請再試一次");
    } catch (cause) {
      setLastQuestionIndex(null);
      setMessages(history);
      setInput(content);
      setError((cause as Error).message);
    } finally {
      setLoading(false);
      setStatus("");
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void send(input);
  }

  function newChat() {
    setConversationId(null);
    selectConversation(null);
    setLastQuestionIndex(null);
    setMessages([]);
    setInput("");
    setError("");
    setMenuOpen(false);
    setShowHistory(false);
  }

  async function removeConversation(item: Conversation) {
    if (!window.confirm(`確定刪除對話「${item.title}」？`)) return;
    try {
      await api<{ ok: boolean }>(`/api/conversations/${item.id}`, { method: "DELETE" });
      setConversations((current) => current.filter((row) => row.id !== item.id));
      if (item.id === conversationId) newChat();
    } catch (cause) {
      setError((cause as Error).message);
    }
  }

  // 已登入使用者點過任一入口後，就不再顯示引導泡泡。
  function dismissPrompt() {
    if (!loggedIn) return;
    setPromptDismissed(true);
    try {
      window.localStorage.setItem(PROMPT_DISMISSED_KEY, "1");
    } catch {
      // 無法寫入時仍於本次瀏覽期間隱藏。
    }
  }

  if (!showsFloatingChat(pathname, loggedIn || previewLoggedIn)) return null;

  return (
    <>
      {open && (
        <section
          id="floating-chat-panel"
          role="dialog"
          aria-label="AI 租屋助手"
          ref={panelRef}
          style={follow?.panel ?? vertical?.panel}
          className={`fixed bottom-24 ${sideClasses} z-40 flex max-h-[min(36rem,calc(100dvh-7rem))] w-[calc(100vw-2rem)] max-w-sm flex-col overflow-hidden rounded-2xl border border-slate-200 bg-cream shadow-2xl shadow-slate-900/20 dark:border-night-border dark:bg-home-night dark:shadow-black/40`}
        >
          <header
            onPointerDown={startHeaderDrag}
            onPointerMove={moveDrag}
            onPointerUp={endDrag}
            onPointerCancel={endDrag}
            onDragStart={(event) => event.preventDefault()}
            title="按住標題列可以拖曳，放開後會靠到左側或右側"
            className={`relative flex touch-none select-none items-center justify-between gap-3 border-b border-slate-200 bg-emerald-700 px-4 py-3 text-white ${dragging ? "cursor-grabbing" : "cursor-grab"} dark:border-night-border dark:bg-emerald-800`}
          >
            <div className="min-w-0">
              <h2 className="truncate font-semibold">{showHistory ? "歷史詢問記錄" : "AI 租屋助手"}</h2>
              <p className="truncate text-xs text-emerald-100">{showHistory ? "切換或管理過去的對話" : "告訴我你的租屋需求"}</p>
            </div>
            <div className="flex shrink-0 items-center gap-1">
              {(loggedIn || previewLoggedIn) && (
                showHistory ? (
                  <button
                    type="button"
                    onClick={() => setShowHistory(false)}
                    className="rounded-lg p-2 text-emerald-50 transition hover:bg-white/15 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
                    aria-label="返回目前對話"
                  >
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} className="h-5 w-5" aria-hidden="true"><path d="m15 18-6-6 6-6" strokeLinecap="round" strokeLinejoin="round" /></svg>
                  </button>
                ) : (
                  <div ref={menuRef} className="relative">
                    <button
                      type="button"
                      onClick={() => setMenuOpen((current) => !current)}
                      className="rounded-lg p-2 text-emerald-50 transition hover:bg-white/15 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
                      aria-label="開啟對話選單"
                      aria-haspopup="menu"
                      aria-expanded={menuOpen}
                    >
                      <svg viewBox="0 0 24 24" fill="currentColor" className="h-5 w-5" aria-hidden="true"><circle cx="5" cy="12" r="1.8" /><circle cx="12" cy="12" r="1.8" /><circle cx="19" cy="12" r="1.8" /></svg>
                    </button>
                    {menuOpen && (
                      <div role="menu" aria-label="對話選單" className="absolute right-0 top-full z-50 mt-2 w-44 overflow-hidden rounded-xl border border-slate-200 bg-white py-1.5 text-slate-700 shadow-xl dark:border-night-border dark:bg-night-card dark:text-slate-100">
                        <button
                          type="button"
                          role="menuitem"
                          className="flex w-full items-center gap-2 px-3 py-2.5 text-left text-sm font-medium transition hover:bg-emerald-50 focus:bg-emerald-50 focus:outline-none dark:hover:bg-emerald-500/10 dark:focus:bg-emerald-500/10"
                          onClick={() => {
                            setMenuOpen(false);
                            setShowHistory(true);
                            void refreshHistory(false);
                          }}
                        >
                          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} className="h-5 w-5" aria-hidden="true"><path d="M4 3h16v14H9l-5 4V3zm4 5h8m-8 4h8" strokeLinecap="round" strokeLinejoin="round" /></svg>
                          歷史詢問記錄
                        </button>
                        <button
                          type="button"
                          role="menuitem"
                          className="flex w-full items-center gap-2 px-3 py-2.5 text-left text-sm font-medium transition hover:bg-emerald-50 focus:bg-emerald-50 focus:outline-none dark:hover:bg-emerald-500/10 dark:focus:bg-emerald-500/10"
                          onClick={newChat}
                        >
                          <span className="flex h-5 w-5 items-center justify-center text-xl leading-none" aria-hidden="true">＋</span>
                          新對話
                        </button>
                      </div>
                    )}
                  </div>
                )
              )}
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="rounded-lg p-1.5 text-emerald-50 transition hover:bg-white/15 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
                aria-label="關閉聊天視窗"
              >
                <ChatIcon open />
              </button>
            </div>
          </header>

          {!loggedIn && !previewLoggedIn ? (
            <div className="flex min-h-64 flex-col items-center justify-center px-6 py-8 text-center">
              <div className={`mb-3 rounded-full bg-emerald-50 p-3 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300`}>
                <CatAvatar className="h-14 w-14 object-contain" />
              </div>
              <p className={`font-medium text-slate-800 dark:text-slate-100`}>登入後開始聊天</p>
              <p className={`mt-1 text-sm leading-6 text-slate-500 dark:text-slate-400`}>助手可以依照需求搜尋、推薦與比較房屋。</p>
              <Link href="/login" className="btn btn-primary mt-4" onClick={() => setOpen(false)}>
                前往登入
              </Link>
            </div>
          ) : (
            <>
              {showHistory ? (
                <section className="min-h-0 flex-1 overflow-y-auto bg-cream p-4 dark:bg-home-night" aria-label="對話紀錄清單">
                  <div className="mb-3 flex items-center gap-3">
                    <p className="flex items-center gap-2 font-bold text-forest dark:text-cream">
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} className="h-6 w-6" aria-hidden="true"><path d="M4 3h16v14H9l-5 4V3zm4 5h8m-8 4h8" strokeLinecap="round" strokeLinejoin="round" /></svg>
                      歷史詢問記錄
                    </p>
                  </div>
                  {historyLoading && conversations.length === 0 ? (
                    <div className="flex min-h-40 items-center justify-center gap-2 text-sm text-slate-500"><Spinner />讀取對話中…</div>
                  ) : conversations.length === 0 ? (
                    <div className="flex min-h-40 flex-col items-center justify-center rounded-xl border border-dashed border-emerald-200 px-4 text-center dark:border-emerald-500/30">
                      <p className="font-medium text-forest dark:text-cream">尚無對話</p>
                      <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">建立新對話，開始聊聊你的理想住處。</p>
                    </div>
                  ) : (
                    <div className="space-y-1">
                      {conversations.map((item) => (
                        <div
                          key={item.id}
                          className={`flex items-center gap-1 rounded-xl ${item.id === conversationId ? "bg-emerald-50 dark:bg-emerald-500/15" : "hover:bg-white/80 dark:hover:bg-white/5"}`}
                        >
                          <button
                            type="button"
                            className="min-w-0 flex-1 truncate px-3 py-3 text-left text-sm font-medium text-slate-700 disabled:opacity-50 dark:text-slate-200"
                            title={item.title}
                            disabled={loading || historyLoading}
                            onClick={() => void openConversation(item.id)}
                          >
                            {item.title}
                          </button>
                          <button
                            type="button"
                            className="shrink-0 rounded-lg px-3 py-2 text-lg leading-none text-slate-400 transition hover:bg-rose-50 hover:text-rose-600 disabled:opacity-50 dark:hover:bg-rose-500/10 dark:hover:text-rose-400"
                            aria-label={`刪除對話：${item.title}`}
                            disabled={loading || historyLoading}
                            onClick={() => void removeConversation(item)}
                          >
                            ×
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </section>
              ) : (
                <>
                  <div
                    ref={messagesContainerRef}
                    role="log"
                    aria-label="AI 對話訊息"
                    className="min-h-0 flex-1 space-y-3 overflow-y-auto bg-cream p-4 [overflow-anchor:none] dark:bg-home-night"
                    aria-live="polite"
                  >
                    {previewLoggedIn && !loggedIn && (
                      <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:bg-amber-500/10 dark:text-amber-200">
                        本機登入預覽模式：可檢查畫面，實際傳送訊息仍需登入後端。
                      </p>
                    )}
                    {messages.length === 0 && (
                      <div className="rounded-xl border border-emerald-100 bg-white p-4 text-sm dark:border-emerald-500/20 dark:bg-home-night-soft">
                        <p className="font-medium text-slate-800 dark:text-slate-100">嗨！想找什麼樣的房屋？</p>
                        <p className="mt-1 leading-6 text-slate-500 dark:text-slate-400">可以告訴我地區、預算、房型或需要的設備。</p>
                        <div className="mt-3 flex flex-wrap gap-2">
                          {starters.map((text) => (
                            <button key={text} type="button" className="chip text-left text-xs" onClick={() => void send(text)}>
                              {text}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    {messages.map((message, index) => (
                      <div
                        key={`${message.role}-${index}`}
                        ref={index === lastQuestionIndex ? lastQuestionRef : undefined}
                        className={`flex ${message.role === "user" ? "justify-end" : "justify-start"}`}
                      >
                        <div
                          className={
                            message.role === "user"
                              ? "max-w-[85%] rounded-2xl rounded-br-md bg-emerald-700 px-3.5 py-2.5 text-sm leading-6 text-white dark:bg-emerald-800"
                              : "w-full max-w-[95%] space-y-2"
                          }
                        >
                          {message.role === "assistant" ? (
                            <>
                              <div className="rounded-2xl rounded-bl-md border border-slate-200 bg-white px-3.5 py-2.5 text-sm leading-6 text-slate-700 shadow-sm dark:border-night-border dark:bg-home-night-soft dark:text-slate-200">
                                <AssistantMarkdown content={message.content} />
                              </div>
                              {message.cards?.length > 0 && (
                                <section className="space-y-2" aria-label="推薦房源">
                                  {message.cards.map((card) => (
                                    <ListingCard
                                      key={card.id}
                                      card={card}
                                      furniture={{}}
                                      compact
                                      onOpenDetail={() => setDetailId(card.id)}
                                    />
                                  ))}
                                </section>
                              )}
                            </>
                          ) : (
                            <p className="whitespace-pre-line">{message.content}</p>
                          )}
                        </div>
                      </div>
                    ))}

                    {loading && (
                      <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
                        <Spinner />
                        <span>{status}</span>
                      </div>
                    )}
                    {error && <p role="alert" className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:bg-rose-500/10 dark:text-rose-300">{error}</p>}
                    <div ref={bottomRef} />
                  </div>

                  <form onSubmit={submit} className="border-t border-slate-200 bg-cream p-3 dark:border-night-border dark:bg-home-night">
                    <div className="flex items-center gap-2">
                      <label htmlFor="floating-chat-input" className="sr-only">輸入租屋需求</label>
                      <input
                        ref={inputRef}
                        id="floating-chat-input"
                        value={input}
                        onChange={(event) => setInput(event.target.value)}
                        placeholder="輸入租屋需求…"
                        disabled={loading}
                        autoComplete="off"
                        className="min-w-0 flex-1 rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-emerald-600 focus:ring-2 focus:ring-emerald-600/15 disabled:opacity-60 dark:border-night-border dark:bg-night-soft dark:text-white dark:caret-emerald-300 dark:placeholder:text-slate-300"
                      />
                      <button type="submit" className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-700 text-white transition hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-emerald-600 dark:hover:bg-emerald-500" disabled={loading || input.trim().length === 0} aria-label="送出訊息">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} className="h-5 w-5" aria-hidden="true">
                          <path d="m5 12 14-7-4 14-3-6-7-1Z" strokeLinejoin="round" />
                        </svg>
                      </button>
                    </div>
                    <div className="mt-2 flex items-center justify-between gap-3 px-1">
                      <p className="text-[11px] text-slate-400 dark:text-slate-500">Enter 送出 · Esc 關閉</p>
                      <Link href="/assistant" className="text-xs font-medium text-emerald-700 hover:underline dark:text-emerald-400">開啟完整助手</Link>
                    </div>
                  </form>
                </>
              )}
            </>
          )}
        </section>
      )}

      {!open && !(loggedIn && promptDismissed) && (
        <button
          type="button"
          onClick={() => {
            dismissPrompt();
            setOpen(true);
          }}
          className={`fixed bottom-24 ${bubbleSideClasses} z-40 w-fit max-w-[calc(100vw-2rem)] rounded-2xl px-4 py-3 text-left text-sm font-medium leading-6 text-slate-700 transition hover:-translate-y-0.5 hover:border-emerald-300 hover:shadow-xl focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-emerald-700 dark:text-slate-100 dark:hover:border-emerald-300 dark:hover:ring-emerald-400/35 ${floatingAssistantSurfaceClasses}`}
          aria-label="開啟 AI 小助手並輸入租屋需求"
          ref={bubbleRef}
          style={follow?.bubble ?? vertical?.bubble}
        >
          {loggedIn
            ? "可以直接點擊我，並輸入租屋相關需求或偏好喔！"
            : "登入後，即可開始與我對話喔!"}
          <span
            // 小尖角指向按鈕：泡泡在按鈕下方時改畫在上緣。
            className={`absolute ${arrowBelow ? "-top-2 border-l border-t" : "-bottom-2 border-b border-r"} ${arrowSide === "left" ? "left-2" : "right-2"} h-4 w-4 rotate-45 border-emerald-200 bg-white dark:border-emerald-400/80 dark:bg-night-card`}
            aria-hidden="true"
          />
        </button>
      )}

      <button
        ref={launcherRef}
        type="button"
        // 拖曳中跟著游標；放開後水平回到停靠側的 class，高度用放開時的位置。
        style={
          dragAt
            ? { left: dragAt.left, right: "auto", bottom: dragAt.bottom }
            : vertical?.launcher
        }
        title="點一下開關；按住可以拖曳，放開後會靠到左側或右側"
        onPointerDown={(event) => startDrag(event, true)}
        onPointerMove={moveDrag}
        onPointerUp={endDrag}
        onPointerCancel={endDrag}
        onDragStart={(event) => event.preventDefault()}
        onClick={() => {
          if (performance.now() < suppressClickUntilRef.current) {
            suppressClickUntilRef.current = 0;
            return;
          }
          dismissPrompt();
          setOpen((current) => {
            if (current) setMenuOpen(false);
            return !current;
          });
        }}
        className={`fixed bottom-5 ${launcherSideClasses} z-40 flex h-16 w-16 touch-none select-none items-center ${dragging ? "cursor-grabbing" : "cursor-grab"} justify-center overflow-hidden rounded-2xl text-white transition hover:-translate-y-0.5 hover:border-emerald-300 hover:shadow-xl focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-emerald-700 sm:bottom-6 dark:hover:border-emerald-300 dark:hover:ring-emerald-400/35 ${floatingAssistantSurfaceClasses}`}
        aria-label={open ? "關閉 AI 租屋助手" : "開啟 AI 租屋助手"}
        aria-expanded={open}
        aria-controls="floating-chat-panel"
      >
        {open ? (
          <span className="flex h-full w-full items-center justify-center bg-emerald-700 dark:bg-emerald-600">
            <ChatIcon open />
          </span>
        ) : (
          CHAT_BUTTON_VARIANT === "walking" ? (
            <span className="cat-walk-sprite h-[3.75rem] w-[3.75rem]" aria-hidden="true" />
          ) : (
            <BlinkingCatAvatar className="h-[3.75rem] w-[3.75rem]" />
          )
        )}
      </button>
      <ListingDetailDialog id={detailId} onClose={() => setDetailId(null)} />
    </>
  );
}

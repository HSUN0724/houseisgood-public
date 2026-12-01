"use client";

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { AssistantMarkdown } from "@/components/AssistantMarkdown";
import { useAssistantConversation } from "@/components/AssistantConversationProvider";
import { ChatAvatar } from "@/components/ChatAvatar";
import { CompareTable } from "@/components/CompareTable";
import { ListingCard } from "@/components/ListingCard";
import { ListingDetailDialog } from "@/components/ListingDetailDialog";
import { LoginGate } from "@/components/LoginGate";
import { RentMedianChart } from "@/components/RentMedianChart";
import { MemberPage } from "@/components/MemberPage";
import { useSearchCriteria } from "@/components/SearchProvider";
import { api, apiStream } from "@/lib/api";
import { hasActiveCriteria } from "@/lib/search-criteria";
import { useLoggedIn } from "@/lib/use-logged-in";
import type {
  AssistantEvent,
  Card,
  ChatResult,
  Conversation,
  ConversationDetail,
  ConversationList,
  Meta,
  MoreCardsResult,
  Relaxation,
  RentComparison,
  StoredMessage,
} from "@/lib/types";

type Message = {
  role: "user" | "assistant";
  id?: number;
  content: string;
  cards?: Card[];
  cardsTotal?: number;
  morePage?: number;
  comparison?: Card[] | null;
  rentComparison?: RentComparison | null;
  relaxations?: Relaxation[];
};

function toMessage(message: StoredMessage): Message {
  return {
    role: message.role,
    id: message.id,
    content: message.content,
    cards: message.cards,
    cardsTotal: message.cards_total,
    comparison: message.comparison,
    rentComparison: message.rent_comparison,
    relaxations: message.relaxations,
  };
}

const starters = [
  "我想找大安區 5 坪左右的套房",
  "大安區 1房1廳1衛，要有冷氣和浴室排風扇",
  "幫我比較前兩間",
  "有冰箱的獨立套房租金比較高嗎？",
];

const catHints = [
  "想住哪裡、預算多少？用平常說話的方式告訴我就好。",
  "有電梯、可開伙、可以養貓……哪些條件對你最重要？",
  "看到喜歡的房子，可以選取 2～4 間，讓我陪你一起比較。",
];

const services = [
  { title: "找房推薦", hint: "依需求推薦合適房源", path: "M3 11l9-8 9 8M5 10v11h14V10M9 21v-7h6v7" },
  { title: "房源比較", hint: "快速整理差異重點", path: "M14 3H5v18h14V8l-5-5zm0 0v5h5M8 12h8m-8 4h8" },
  { title: "條件建議", hint: "一起釐清租屋需求", path: "M9 18h6m-6 3h6M8 14a7 7 0 1 1 8 0l-1 3H9l-1-3z" },
];

function Spinner({ className }: { className: string }) {
  return (
    <span className={`relative flex shrink-0 ${className}`} aria-hidden="true">
      <span className="absolute inset-0 rounded-full border-2 border-emerald-600/20 dark:border-emerald-400/20" />
      <span className="absolute inset-0 animate-spin rounded-full border-2 border-transparent border-t-emerald-600 dark:border-t-emerald-400" />
    </span>
  );
}

export default function AssistantPage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [conversationId, setConversationId] = useState<number | null>(null);
  const [input, setInput] = useState("");
  const [meta, setMeta] = useState<Meta | null>(null);
  const [loading, setLoading] = useState(false);
  const [moreLoading, setMoreLoading] = useState<number | null>(null);
  const [steps, setSteps] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<number[]>([]);
  const [detailId, setDetailId] = useState<number | null>(null);
  const [catHint, setCatHint] = useState(0);
  const bottom = useRef<HTMLDivElement>(null);
  const lastQuestion = useRef<HTMLDivElement>(null);
  const lastQuestionIndex = useRef<number | null>(null);
  const conversationLoadRequest = useRef(0);
  const loggedIn = useLoggedIn();
  const searchCriteria = useSearchCriteria();
  const {
    activeConversationId,
    conversationChanged,
    selectConversation,
  } = useAssistantConversation();

  const open = useCallback(async (id: number) => {
    const requestId = ++conversationLoadRequest.current;
    try {
      const data = await api<ConversationDetail>(`/api/conversations/${id}`);
      if (requestId !== conversationLoadRequest.current) return;
      lastQuestionIndex.current = null;
      setConversationId(data.id);
      selectConversation(data.id);
      setMessages(data.messages.map(toMessage));
      setSelected([]);
      setDetailId(null);
      setError("");
    } catch (e) {
      setError((e as Error).message);
    }
  }, [selectConversation]);

  useEffect(() => {
    api<Meta>("/api/meta").then(setMeta).catch(() => undefined);
  }, []);

  useEffect(() => {
    if (!loggedIn) return;
    const loadRequestAtStart = conversationLoadRequest.current;
    api<ConversationList>("/api/conversations")
      .then((data) => {
        setConversations(data.items);
        if (loadRequestAtStart !== conversationLoadRequest.current) return;
        const target = typeof activeConversationId === "number" && data.items.some((item) => item.id === activeConversationId)
          ? activeConversationId
          : activeConversationId === null
            ? undefined
            : data.items[0]?.id;
        if (target != null) void open(target);
      })
      .catch(() => undefined);
  }, [loggedIn, open]);

  useLayoutEffect(() => {
    const question = lastQuestion.current;
    if (lastQuestionIndex.current !== null && question) {
      const scrollMarginTop = Number.parseFloat(window.getComputedStyle(question).scrollMarginTop) || 0;
      window.scrollTo?.({
        top: Math.max(0, window.scrollY + question.getBoundingClientRect().top - scrollMarginTop),
        behavior: "auto",
      });
      return;
    }
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading, steps.length]);

  function remember(data: ChatResult) {
    conversationChanged(data.conversation_id);
    setConversations((current) => [
      {
        id: data.conversation_id,
        title: data.title,
        updated_at: new Date().toISOString(),
      },
      ...current.filter((item) => item.id !== data.conversation_id),
    ]);
  }

  async function send(text: string, listingIds?: number[]): Promise<boolean> {
    const content = text.trim();
    if (!content || loading) return false;
    setError("");
    const history = messages;
    conversationLoadRequest.current += 1;
    lastQuestionIndex.current = history.length;
    setMessages([...history, { role: "user", content }]);
    setInput("");
    setLoading(true);
    setSteps([]);
    let gotResult = false;
    try {
      await apiStream<AssistantEvent>(
        "/api/assistant/chat",
        {
          method: "POST",
          body: JSON.stringify({
            conversation_id: conversationId,
            message: content,
            listing_ids: listingIds,
            ...(hasActiveCriteria(searchCriteria)
              ? { criteria: searchCriteria }
              : {}),
          }),
        },
        (event) => {
          if (event.type === "status") {
            setSteps((current) =>
              current[current.length - 1] === event.label
                ? current
                : [...current, event.label],
            );
            return;
          }
          if (event.type === "error") throw new Error(event.detail);
          gotResult = true;
          setConversationId(event.conversation_id);
          setMessages([...history, ...event.messages.map(toMessage)]);
          remember(event);
        },
      );
      if (!gotResult) throw new Error("助手沒有回覆，請再試一次");
      return true;
    } catch (e) {
      lastQuestionIndex.current = null;
      setMessages(history);
      setInput(content);
      setError((e as Error).message);
      return false;
    } finally {
      setLoading(false);
      setSteps([]);
    }
  }

  function toggleSelected(id: number) {
    setSelected((current) => {
      if (current.includes(id)) return current.filter((item) => item !== id);
      if (current.length >= 4) return current;
      return [...current, id];
    });
  }

  async function compareSelected() {
    if (loading || selected.length < 2 || selected.length > 4) return;
    const ok = await send(
      `請比較我勾選的這 ${selected.length} 間房屋，分別說明每一間好在哪裡，以及它們之間的差別。`,
      selected,
    );
    if (ok) setSelected([]);
  }

  async function applyRelaxation(step: Relaxation) {
    if (!conversationId || loading) return;
    lastQuestionIndex.current = null;
    setError("");
    const history = messages;
    setLoading(true);
    setSteps(["正在套用放寬條件並重新搜尋…"]);
    try {
      const data = await api<ChatResult>("/api/assistant/relax", {
        method: "POST",
        body: JSON.stringify({ conversation_id: conversationId, kind: step.kind }),
      });
      setMessages([...history, ...data.messages.map(toMessage)]);
      remember(data);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
      setSteps([]);
    }
  }

  async function loadMore(index: number) {
    const message = messages[index];
    if (!conversationId || !message?.id || moreLoading !== null) return;
    lastQuestionIndex.current = null;
    const page = (message.morePage ?? 1) + 1;
    setMoreLoading(index);
    try {
      const data = await api<MoreCardsResult>("/api/assistant/more", {
        method: "POST",
        body: JSON.stringify({
          conversation_id: conversationId,
          message_id: message.id,
          page,
        }),
      });
      setMessages((current) =>
        current.map((item, position) => {
          if (position !== index) return item;
          const seen = new Set((item.cards ?? []).map((card) => card.id));
          const fresh = data.items.filter((card) => !seen.has(card.id));
          const cards = [...(item.cards ?? []), ...fresh];
          return {
            ...item,
            cards,
            morePage: page,
            // 空頁代表沒有更多了，直接收起按鈕。
            cardsTotal: data.items.length === 0 ? cards.length : data.total,
          };
        })
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setMoreLoading(null);
    }
  }

  function newChat() {
    conversationLoadRequest.current += 1;
    lastQuestionIndex.current = null;
    setCatHint(0);
    setConversationId(null);
    selectConversation(null);
    setMessages([]);
    setInput("");
    setSelected([]);
    setDetailId(null);
    setError("");
  }

  async function remove(item: Conversation) {
    if (!window.confirm(`確定刪除對話「${item.title}」？`)) return;
    try {
      await api<{ ok: boolean }>(`/api/conversations/${item.id}`, { method: "DELETE" });
      setConversations((current) => current.filter((row) => row.id !== item.id));
      if (item.id === conversationId) newChat();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <div className="assistant-page">
    <MemberPage title="AI 租屋助手" description="把想住的樣子告訴 WOW 貓，一起找到適合你的家。">
    {!loggedIn ? <LoginGate headingLevel={2} message="AI 租屋助手只供登入租客使用。" /> : (
    <div className="space-y-5">
      <div className="assistant-layout grid items-stretch gap-4 lg:grid-cols-[300px_minmax(0,1fr)]">
        <aside className="assistant-history card flex min-w-0 flex-col p-4">
          <div className="flex items-center justify-between gap-2 px-1 pb-2">
            <p className="flex items-center gap-2 text-base font-bold text-forest dark:text-cream">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} className="h-6 w-6" aria-hidden="true"><path d="M4 3h16v14H9l-5 4V3zm4 5h8m-8 4h8" strokeLinecap="round" strokeLinejoin="round" /></svg>
              對話紀錄
            </p>
            <button
              className="btn btn-soft px-2.5 py-1 text-xs disabled:opacity-50"
              disabled={loading}
              onClick={newChat}
            >
              ＋ 新對話
            </button>
          </div>
          {conversations.length === 0 ? (
            <div className="assistant-history-empty flex flex-1 flex-col items-center justify-center gap-3 rounded-2xl p-5 text-center">
              <svg viewBox="0 0 64 64" fill="none" stroke="currentColor" strokeWidth={2.5} className="mb-2 h-14 w-14 text-forest/40 dark:text-cream/40" aria-hidden="true"><path d="M52 29a22 22 0 0 1-30 20L9 54l4-13a22 22 0 1 1 39-12Z" strokeLinejoin="round" /><path d="M23 29h.01M32 29h.01M41 29h.01" strokeWidth={5} strokeLinecap="round" /></svg>
              <p className="font-semibold text-forest dark:text-cream">尚無對話</p>
              <p className="text-sm leading-6 text-forest/60 dark:text-cream/60">開始聊聊你的理想住處。</p>
            </div>
          ) : (
            <div className="max-h-44 space-y-1 overflow-y-auto lg:max-h-[60vh]">
              {conversations.map((item) => (
                <div
                  key={item.id}
                  className={`flex items-center gap-1 rounded-lg ${
                    item.id === conversationId
                      ? "bg-emerald-50 dark:bg-emerald-500/10"
                      : "hover:bg-slate-50 dark:hover:bg-white/5"
                  }`}
                >
                  <button
                    className="min-w-0 flex-1 truncate px-2 py-2 text-left text-sm text-slate-700 disabled:opacity-50 dark:text-slate-200"
                    title={item.title}
                    disabled={loading}
                    onClick={() => void open(item.id)}
                  >
                    {item.title}
                  </button>
                  <button
                    className="shrink-0 rounded-md px-2 py-1 text-base leading-none text-slate-400 hover:text-rose-600 disabled:opacity-50 dark:hover:text-rose-400"
                    aria-label={`刪除對話：${item.title}`}
                    disabled={loading}
                    onClick={() => void remove(item)}
                  >
                    ×
                  </button>
                </div>
              ))}
            </div>
          )}
        </aside>

        <div className="assistant-panel card min-w-0 space-y-5 p-4 [overflow-anchor:none] sm:p-5">
          <header className="assistant-panel-heading flex items-center gap-3 border-b border-forest/10 pb-4 dark:border-white/10">
            <ChatAvatar kind="assistant" active={loading} />
            <div>
              <h2 className="text-lg font-bold text-forest dark:text-cream">WOW 貓</h2>
              <p className="mt-1 text-xs text-forest/60 dark:text-cream/60" aria-live="polite">{loading ? "正在專心幫你找答案…" : "隨時陪你找房"}</p>
            </div>
            {loading && <span className="assistant-typing ml-auto" aria-hidden="true"><i /><i /><i /></span>}
          </header>
          {messages.length === 0 && (
            <section className="assistant-welcome text-center">
              <button type="button" className="assistant-cat-scene mx-auto block rounded-3xl transition-transform hover:-translate-y-1 active:scale-[0.98]" onClick={() => setCatHint((current) => (current + 1) % catHints.length)} aria-label="點一下 WOW 貓，看看找房提示">
                <img src="/assistant/cat-focused.webp" alt="坐在軟墊上專心聆聽的 WOW 貓" width={1000} height={750} />
              </button>
              <h3 className="font-display text-2xl font-black text-forest sm:text-3xl dark:text-cream">嗨！我是你的租屋小幫手</h3>
              <p className="mx-auto mt-3 max-w-xl text-sm leading-6 text-forest/70 dark:text-cream/70" aria-live="polite">{catHints[catHint]}</p>
              <div className="assistant-services my-6 grid gap-4 sm:grid-cols-3">
                {services.map((service) => <div key={service.title} className="flex items-center justify-center gap-3 text-left"><span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-emerald-50 text-forest dark:bg-forest-soft/30 dark:text-cream"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.7} className="h-6 w-6" aria-hidden="true"><path d={service.path} strokeLinecap="round" strokeLinejoin="round" /></svg></span><div><p className="text-sm font-bold text-forest dark:text-cream">{service.title}</p><p className="mt-1 text-xs text-forest/60 dark:text-cream/60">{service.hint}</p></div></div>)}
              </div>
              <p className="flex items-center gap-4 text-xs text-forest/50 before:h-px before:flex-1 before:bg-forest/10 after:h-px after:flex-1 after:bg-forest/10 dark:text-cream/50 dark:before:bg-white/10 dark:after:bg-white/10">你可以這樣問</p>
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {starters.map((text) => (
                  <button key={text} className="chip text-left" onClick={() => send(text)}>
                    {text}
                  </button>
                ))}
              </div>
            </section>
          )}

          {messages.map((message, index) => (
            <div
              key={index}
              ref={index === lastQuestionIndex.current ? lastQuestion : undefined}
              className="scroll-mt-24 space-y-3"
            >
              <div
                className={`flex items-start gap-2 sm:gap-3 ${message.role === "user" ? "flex-row-reverse" : ""}`}
              >
                <ChatAvatar kind={message.role} />
                <div
                  className={
                    message.role === "user"
                      ? "max-w-[85%] rounded-2xl rounded-br-md bg-forest px-4 py-3 text-sm leading-6 text-cream shadow-sm dark:bg-forest-soft"
                      : "max-w-[90%] rounded-2xl rounded-bl-md border border-forest/10 bg-cream-card px-4 py-3 text-sm leading-6 text-forest shadow-sm dark:border-home-night-border dark:bg-home-night-card dark:text-cream dark:shadow-none"
                  }
                >
                  {message.role === "assistant" ? (
                    <AssistantMarkdown content={message.content} />
                  ) : (
                    <p className="whitespace-pre-line">{message.content}</p>
                  )}
                </div>
              </div>

              {message.rentComparison && (
                <RentMedianChart data={message.rentComparison} />
              )}

              {message.relaxations && message.relaxations.length > 0 && (
                <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm dark:border-amber-500/30 dark:bg-amber-500/10">
                  <p className="mb-2 font-medium text-amber-900 dark:text-amber-200">找不到房源，試試放寬：</p>
                  <div className="space-y-2">
                    {message.relaxations.map((step) => (
                      <div
                        key={step.kind}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-white/70 px-3 py-2 dark:bg-white/5"
                      >
                        <span className="text-amber-900 dark:text-amber-100">{step.description}</span>
                        <button
                          className="btn bg-amber-600 px-3 py-1.5 text-xs text-white hover:bg-amber-700 dark:hover:bg-amber-500"
                          disabled={loading}
                          onClick={() => applyRelaxation(step)}
                        >
                          同意並重搜
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {message.cards && message.cards.length > 0 && (
                <div className="space-y-3">
                  <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
                    {message.cards.map((card) => (
                      <ListingCard
                        key={card.id}
                        card={card}
                        furniture={meta?.furniture ?? {}}
                        onOpenDetail={() => setDetailId(card.id)}
                        selection={{
                          selected: selected.includes(card.id),
                          disabled: !selected.includes(card.id) && selected.length >= 4,
                          onToggle: () => toggleSelected(card.id),
                          label: `選取「${card.title ?? card.id}」進行比較`,
                        }}
                      />
                    ))}
                  </div>
                  {message.cards.length < (message.cardsTotal ?? 0) && (
                    <div className="flex justify-center">
                      <button
                        className="btn btn-ghost px-4 py-1.5 text-xs"
                        disabled={moreLoading !== null}
                        onClick={() => loadMore(index)}
                      >
                        {moreLoading === index
                          ? "載入中…"
                          : `顯示更多（${message.cards.length}／${message.cardsTotal}）`}
                      </button>
                    </div>
                  )}
                </div>
              )}

              {message.comparison && message.comparison.length > 0 && (
                <CompareTable
                  items={message.comparison}
                  furniture={meta?.furniture ?? {}}
                  amenities={meta?.amenities ?? {}}
                  onOpenDetail={(item) => setDetailId(item.id)}
                />
              )}
            </div>
          ))}

          {loading && (
            <div className="flex max-w-[95%] items-start gap-3" data-state="thinking">
              <ChatAvatar kind="assistant" active />
              <div className="card p-3.5">
                <div
                  className="flex items-center gap-2 text-sm font-medium text-slate-700 dark:text-slate-200"
                  aria-hidden="true"
                >
                  <Spinner className="h-4 w-4" />
                  WOW 貓正在想一想
                </div>
                <ol
                  className="mt-2.5 space-y-1.5 border-t border-slate-100 pt-2.5 text-xs dark:border-white/10"
                  aria-hidden="true"
                >
                  {steps.length === 0 && (
                    <li className="text-slate-400 dark:text-slate-500">正在準備回覆…</li>
                  )}
                  {steps.map((label, index) => {
                    const active = index === steps.length - 1;
                    return (
                      <li key={`${label}-${index}`} className="flex items-center gap-2">
                        {active ? (
                          <Spinner className="h-3 w-3" />
                        ) : (
                          <svg
                            viewBox="0 0 16 16"
                            fill="none"
                            stroke="currentColor"
                            strokeWidth={2}
                            className="h-3 w-3 shrink-0 text-emerald-600 dark:text-emerald-400"
                            aria-hidden="true"
                          >
                            <path d="m3.5 8.5 3 3 6-7" strokeLinecap="round" strokeLinejoin="round" />
                          </svg>
                        )}
                        <span
                          className={
                            active
                              ? "font-medium text-slate-700 dark:text-slate-200"
                              : "text-slate-400 dark:text-slate-500"
                          }
                        >
                          {label}
                        </span>
                      </li>
                    );
                  })}
                </ol>
                <p className="sr-only" role="status" aria-live="polite">
                  {steps[steps.length - 1] ?? "助手正在處理…"}
                </p>
              </div>
            </div>
          )}
          <div ref={bottom} className="h-1 scroll-mb-40" />

          {error && (
            <p role="alert" className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700 ring-1 ring-rose-200 dark:bg-rose-500/10 dark:text-rose-300 dark:ring-rose-500/30">
              {error}
            </p>
          )}

          <div className="assistant-compose relative z-20 space-y-2">
            {selected.length > 0 && (
              <div className="card flex flex-wrap items-center gap-2 px-3 py-2 text-sm">
                <span className="font-medium text-slate-800 dark:text-slate-200">
                  已選 {selected.length} 間
                </span>
                <span className="text-xs text-slate-400 dark:text-slate-500">
                  勾選 2–4 間後比較
                </span>
                <button
                  type="button"
                  className="btn btn-primary ml-auto px-3 py-1.5 text-xs"
                  disabled={loading || selected.length < 2}
                  onClick={() => void compareSelected()}
                >
                  比較所選
                </button>
                <button
                  type="button"
                  className="btn btn-ghost px-3 py-1.5 text-xs"
                  disabled={loading}
                  onClick={() => setSelected([])}
                >
                  清除
                </button>
              </div>
            )}
            <form
              className="card flex items-end gap-2 p-2 shadow-lg focus-within:ring-2 focus-within:ring-emerald-600 focus-within:ring-offset-2 focus-within:ring-offset-surface dark:shadow-black/40 dark:focus-within:ring-emerald-400 dark:focus-within:ring-offset-night"
              onSubmit={(event) => {
                event.preventDefault();
                void send(input);
              }}
            >
              <label htmlFor="assistant-input" className="sr-only">
                輸入租屋問題
              </label>
              <input
                id="assistant-input"
                className="min-w-0 w-full border-0 bg-transparent px-3 py-2.5 text-sm placeholder:text-slate-400 focus-visible:ring-0 focus-visible:ring-offset-0 dark:text-slate-100 dark:placeholder:text-slate-400"
                placeholder="例如：大安區 1房1廳1衛，要有冷氣"
                value={input}
                onChange={(e) => setInput(e.target.value)}
              />
              <button className="btn btn-primary shrink-0 px-4" disabled={loading || !input.trim()}>
                送出
              </button>
            </form>
            <p className="text-center text-[11px] text-slate-400 dark:text-slate-500">
              助手只回答租屋問題；對話會自動保存，可從左側切換或刪除。
            </p>
          </div>
        </div>
      </div>
      <ListingDetailDialog id={detailId} onClose={() => setDetailId(null)} />
    </div>
    )}
    </MemberPage>
    </div>
  );
}

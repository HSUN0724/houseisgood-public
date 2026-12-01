"use client";

import { useCallback, useEffect, useState } from "react";

import { PromoImage } from "@/components/PromoCarousel";
import {
  createPromo,
  deletePromo,
  fetchAdminPromos,
  fromLocalInput,
  isExternalLink,
  movePromo,
  PROMO_IMAGE_TYPES,
  PROMO_MAX_IMAGE_BYTES,
  promoLabel,
  promoStatus,
  toLocalInput,
  updatePromo,
  type PromoAdminSlide,
  type PromoInput,
} from "@/lib/promos";

type Draft = {
  title: string;
  description: string;
  link_url: string;
  enabled: boolean;
  starts_at: string;
  ends_at: string;
};

const EMPTY_DRAFT: Draft = {
  title: "",
  description: "",
  link_url: "",
  enabled: true,
  starts_at: "",
  ends_at: "",
};

function toDraft(slide: PromoAdminSlide): Draft {
  return {
    title: slide.title,
    description: slide.description ?? "",
    link_url: slide.link_url ?? "",
    enabled: slide.enabled,
    starts_at: toLocalInput(slide.starts_at),
    ends_at: toLocalInput(slide.ends_at),
  };
}

function toInput(draft: Draft): PromoInput {
  return {
    title: draft.title.trim(),
    description: draft.description.trim() || null,
    link_url: draft.link_url.trim() || null,
    enabled: draft.enabled,
    starts_at: fromLocalInput(draft.starts_at),
    ends_at: fromLocalInput(draft.ends_at),
  };
}

function periodLabel(slide: PromoAdminSlide): string {
  const format = (iso: string | null) => (iso ? toLocalInput(iso).replace("T", " ") : "");
  if (!slide.starts_at && !slide.ends_at) return "不限";
  return `${format(slide.starts_at) || "即日起"} ～ ${format(slide.ends_at) || "不限"}`;
}

const STATUS_STYLE: Record<ReturnType<typeof promoStatus>, string> = {
  刊登中: "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300",
  尚未開始: "bg-sky-50 text-sky-700 dark:bg-sky-500/10 dark:text-sky-300",
  已結束: "bg-slate-100 text-slate-600 dark:bg-white/10 dark:text-slate-300",
  停用: "bg-slate-100 text-slate-600 dark:bg-white/10 dark:text-slate-300",
};

function DraftFields({
  draft,
  onChange,
  idPrefix,
  fromLink = false,
}: {
  draft: Draft;
  onChange: (draft: Draft) => void;
  idPrefix: string;
  /** 只填網址新增時，標題留空會改用對方網站的標題。 */
  fromLink?: boolean;
}) {
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      <label className="text-xs text-slate-600 dark:text-slate-300">
        {fromLink ? "標題（可留空，會用對方網站的標題）" : "標題（可留空）"}
        <input
          className="input mt-1"
          value={draft.title}
          maxLength={100}
          aria-label={`${idPrefix}標題`}
          onChange={(event) => onChange({ ...draft, title: event.target.value })}
        />
      </label>
      <label className="text-xs text-slate-600 dark:text-slate-300">
        點擊後前往（可留空）
        <input
          className="input mt-1"
          value={draft.link_url}
          maxLength={500}
          placeholder="/landlord 或 https://…"
          aria-label={`${idPrefix}連結`}
          onChange={(event) => onChange({ ...draft, link_url: event.target.value })}
        />
      </label>
      <label className="text-xs text-slate-600 dark:text-slate-300 sm:col-span-2">
        說明（沒有圖片時顯示在文字卡片上，可留空）
        <input
          className="input mt-1"
          value={draft.description}
          maxLength={200}
          aria-label={`${idPrefix}說明`}
          onChange={(event) => onChange({ ...draft, description: event.target.value })}
        />
      </label>
      <label className="text-xs text-slate-600 dark:text-slate-300">
        開始時間（留空為立即）
        <input
          className="input mt-1"
          type="datetime-local"
          value={draft.starts_at}
          aria-label={`${idPrefix}開始時間`}
          onChange={(event) => onChange({ ...draft, starts_at: event.target.value })}
        />
      </label>
      <label className="text-xs text-slate-600 dark:text-slate-300">
        結束時間（留空為不限）
        <input
          className="input mt-1"
          type="datetime-local"
          value={draft.ends_at}
          aria-label={`${idPrefix}結束時間`}
          onChange={(event) => onChange({ ...draft, ends_at: event.target.value })}
        />
      </label>
      <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
        <input
          type="checkbox"
          checked={draft.enabled}
          aria-label={`${idPrefix}啟用`}
          onChange={(event) => onChange({ ...draft, enabled: event.target.checked })}
        />
        啟用
      </label>
    </div>
  );
}

/**
 * 搜尋頁輪播的維護頁。
 *
 * 圖片不能直接替換：要換圖就新增一張、刪掉舊的，舊檔才會一起從物件儲存清掉。
 */
export function AdminPromos() {
  const [slides, setSlides] = useState<PromoAdminSlide[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busyId, setBusyId] = useState<number | "new" | null>(null);

  const [showForm, setShowForm] = useState(false);
  const [draft, setDraft] = useState<Draft>(EMPTY_DRAFT);
  const [image, setImage] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  // 換 key 才能清掉 <input type="file"> 顯示的檔名。
  const [fileKey, setFileKey] = useState(0);

  const [editingId, setEditingId] = useState<number | null>(null);
  const [editDraft, setEditDraft] = useState<Draft>(EMPTY_DRAFT);

  const load = useCallback(async () => {
    try {
      setSlides(await fetchAdminPromos());
      setError("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!image) {
      setPreview(null);
      return;
    }
    const url = URL.createObjectURL(image);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [image]);

  function clearImage() {
    setImage(null);
    setFileKey((key) => key + 1);
  }

  function pickImage(file: File | null) {
    setError("");
    if (file && !PROMO_IMAGE_TYPES.includes(file.type)) {
      setError("圖片僅支援 JPEG、PNG、WebP");
      return;
    }
    if (file && file.size > PROMO_MAX_IMAGE_BYTES) {
      setError("圖片不得超過 5 MB");
      return;
    }
    setImage(file);
  }

  async function run(id: number | "new", action: () => Promise<unknown>, message: string) {
    setBusyId(id);
    setError("");
    setNotice("");
    try {
      await action();
      setNotice(message);
      await load();
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    } finally {
      setBusyId(null);
    }
  }

  async function create(event: React.FormEvent) {
    event.preventDefault();
    if (!image && !isExternalLink(draft.link_url)) {
      setError("請選擇圖片，或在「點擊後前往」填外部網址（https://…）讓系統抓預覽圖");
      return;
    }
    const ok = await run(
      "new",
      () => createPromo(toInput(draft), image),
      image ? "已新增，搜尋頁約一分鐘內會更新" : "已抓取網址預覽並新增，搜尋頁約一分鐘內會更新"
    );
    if (ok) {
      setDraft(EMPTY_DRAFT);
      clearImage();
      setShowForm(false);
    }
  }

  async function saveEdit(slide: PromoAdminSlide) {
    const ok = await run(slide.id, () => updatePromo(slide.id, toInput(editDraft)), "已儲存");
    if (ok) setEditingId(null);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
            搜尋頁輪播
          </h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            顯示在搜尋頁篩選條件下方，每 5 秒換一張；只會出現「刊登中」的圖，依下表順序播放。
          </p>
        </div>
        <button
          type="button"
          className="btn btn-primary"
          onClick={() => setShowForm((open) => !open)}
        >
          {showForm ? "取消新增" : "新增輪播圖"}
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="flex flex-wrap items-center gap-3 rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-500/10 dark:text-rose-300"
        >
          <span>{error}</span>
          <button type="button" className="btn btn-ghost" onClick={() => void load()}>
            重試
          </button>
        </div>
      )}

      {notice && (
        <p
          role="status"
          className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800 dark:bg-emerald-500/10 dark:text-emerald-300"
        >
          {notice}
        </p>
      )}

      {showForm && (
        <form onSubmit={create} className="card space-y-3 p-4">
          <div className="grid gap-4 md:grid-cols-[12rem_minmax(0,1fr)]">
            <div className="space-y-2">
              <div className="mx-auto aspect-[9/16] w-40 overflow-hidden rounded-lg bg-slate-100 dark:bg-white/5">
                {preview ? (
                  <PromoImage src={preview} alt="預覽" loading="eager" />
                ) : (
                  <p className="flex h-full items-center justify-center px-3 text-center text-xs text-slate-400">
                    任何比例都可以：手機版照圖片比例顯示；
                    <br />
                    電腦版固定直式 9:16（建議 1080×1920），其他比例四周補模糊背景。
                    <br />
                    不上傳也可以：會自動抓網址的分享圖
                  </p>
                )}
              </div>
              <input
                key={fileKey}
                type="file"
                accept={PROMO_IMAGE_TYPES.join(",")}
                aria-label="圖片"
                className="block w-full text-xs"
                onChange={(event) => pickImage(event.target.files?.[0] ?? null)}
              />
              <p className="text-xs text-slate-400">
                上方為電腦版樣子。JPEG／PNG／WebP，5 MB 以內；可不上傳。
              </p>
              {image && (
                <button type="button" className="btn btn-ghost py-1 text-xs" onClick={clearImage}>
                  改用網址預覽
                </button>
              )}
            </div>
            <DraftFields
              draft={draft}
              onChange={setDraft}
              idPrefix="新增"
              fromLink={!image}
            />
          </div>
          <button className="btn btn-primary py-1" disabled={busyId === "new"}>
            {busyId === "new" ? (image ? "上傳中…" : "抓取網址預覽中…") : "新增"}
          </button>
        </form>
      )}

      {loading ? (
        <p className="text-sm text-slate-500 dark:text-slate-400" role="status">
          載入輪播圖…
        </p>
      ) : slides.length === 0 ? (
        <p className="card p-6 text-center text-sm text-slate-500 dark:text-slate-400">
          還沒有輪播圖；新增之後搜尋頁才會出現這個區塊。
        </p>
      ) : (
        <div className="card overflow-x-auto p-0">
          <table className="w-full min-w-[52rem] text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-left text-xs text-slate-500 dark:border-night-border dark:text-slate-400">
                <th scope="col" className="p-3 font-medium">順序</th>
                <th scope="col" className="p-3 font-medium">圖片</th>
                <th scope="col" className="p-3 font-medium">標題／連結</th>
                <th scope="col" className="p-3 font-medium">刊登期間</th>
                <th scope="col" className="p-3 font-medium">狀態</th>
                <th scope="col" className="p-3 text-right font-medium">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-night-border">
              {slides.map((slide, position) => {
                const busy = busyId === slide.id;
                const status = promoStatus(slide);
                if (editingId === slide.id) {
                  return (
                    <tr key={slide.id}>
                      <td colSpan={6} className="space-y-3 p-3">
                        <DraftFields draft={editDraft} onChange={setEditDraft} idPrefix="編輯" />
                        <div className="flex gap-2">
                          <button
                            type="button"
                            className="btn btn-primary py-1"
                            disabled={busy}
                            onClick={() => void saveEdit(slide)}
                          >
                            {busy ? "儲存中…" : "儲存"}
                          </button>
                          <button
                            type="button"
                            className="btn btn-ghost py-1"
                            onClick={() => setEditingId(null)}
                          >
                            取消
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                }
                return (
                  <tr key={slide.id} className="align-middle">
                    <td className="p-3 whitespace-nowrap">
                      <button
                        type="button"
                        className="btn btn-ghost px-2 py-1"
                        aria-label={`${promoLabel(slide)} 往前移`}
                        disabled={busy || position === 0}
                        onClick={() => void run(slide.id, () => movePromo(slide.id, "up"), "已調整順序")}
                      >
                        ↑
                      </button>
                      <button
                        type="button"
                        className="btn btn-ghost px-2 py-1"
                        aria-label={`${promoLabel(slide)} 往後移`}
                        disabled={busy || position === slides.length - 1}
                        onClick={() => void run(slide.id, () => movePromo(slide.id, "down"), "已調整順序")}
                      >
                        ↓
                      </button>
                    </td>
                    <td className="p-3">
                      {slide.image_url ? (
                        <span className="block aspect-[9/16] w-16 overflow-hidden rounded">
                          <PromoImage src={slide.image_url} alt={promoLabel(slide)} />
                        </span>
                      ) : (
                        <span className="flex aspect-[9/16] w-16 items-center justify-center rounded bg-forest px-1 text-center text-xs text-cream">
                          文字卡片
                        </span>
                      )}
                    </td>
                    <td className="p-3">
                      <p className="text-slate-700 dark:text-slate-200">
                        {slide.title || (
                          <span className="text-slate-400">（未填標題）</span>
                        )}
                      </p>
                      {slide.description && (
                        <p className="text-xs text-slate-500 dark:text-slate-400">{slide.description}</p>
                      )}
                      <p className="text-xs text-slate-400 break-all">{slide.link_url ?? "（無連結）"}</p>
                    </td>
                    <td className="p-3 text-xs tabular-nums text-slate-500 dark:text-slate-400">
                      {periodLabel(slide)}
                    </td>
                    <td className="p-3">
                      <span className={`rounded-full px-2 py-0.5 text-xs ${STATUS_STYLE[status]}`}>
                        {status}
                      </span>
                    </td>
                    <td className="p-3 text-right whitespace-nowrap">
                      <button
                        type="button"
                        className="btn btn-ghost py-1"
                        disabled={busy}
                        onClick={() =>
                          void run(
                            slide.id,
                            () => updatePromo(slide.id, { enabled: !slide.enabled }),
                            slide.enabled ? "已停用" : "已啟用"
                          )
                        }
                      >
                        {slide.enabled ? "停用" : "啟用"}
                      </button>
                      <button
                        type="button"
                        className="btn btn-ghost ml-1 py-1"
                        disabled={busy}
                        onClick={() => {
                          setEditDraft(toDraft(slide));
                          setEditingId(slide.id);
                        }}
                      >
                        編輯
                      </button>
                      <button
                        type="button"
                        className="btn btn-ghost ml-1 py-1 text-rose-600 dark:text-rose-400"
                        disabled={busy}
                        onClick={() => {
                          if (!window.confirm(`確定刪除「${promoLabel(slide)}」？圖片會一併刪除。`)) return;
                          void run(slide.id, () => deletePromo(slide.id), "已刪除");
                        }}
                      >
                        刪除
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

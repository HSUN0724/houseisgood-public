"use client";

import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { LandlordEnvironmentAnalysis } from "@/components/LandlordEnvironmentAnalysis";
import { LoginGate } from "@/components/LoginGate";
import { MemberPage } from "@/components/MemberPage";
import { Toast, useToast } from "@/components/Toast";
import { addressFields, emptyAddress, joinAddress, splitAddress, type AddressParts } from "@/lib/landlord-address";
import { api, NETWORK_ERROR } from "@/lib/api";
import { cityDistricts } from "@/lib/search-form";
import { useLoggedIn } from "@/lib/use-logged-in";

const kinds = ["整層住家", "獨立套房", "分租套房", "雅房"];
const equipment = {
  has_washing_machine: "洗衣機", has_refrigerator: "冰箱", has_tv: "電視", has_air_conditioner: "冷氣",
  has_water_heater: "熱水器", has_internet: "網路", has_cable: "第四台", has_gas: "天然瓦斯",
};
const furniture = { has_bed: "床", has_wardrobe: "衣櫃", has_sofa: "沙發", table: "桌子", chair: "椅子" };
const livingAmenities = { mrt: "捷運", bus: "公車", train: "火車站", convenience_store: "超商", supermarket: "超市", market: "傳統市場", school: "學校", park: "公園", hospital: "醫院" };
const livingIcons = { mrt: "transport", bus: "bus", train: "transport", convenience_store: "store", supermarket: "shopping", market: "store", school: "school", park: "park", hospital: "hospital" };
const livingGroups = [
  { title: "交通", keys: ["mrt", "bus", "train"] },
  { title: "購物採買", keys: ["convenience_store", "supermarket", "market"] },
  { title: "周邊設施", keys: ["school", "park", "hospital"] },
] as const;
const sections = [
  { id: "basic", title: "基本資料", icon: "home", description: "從房型與空間開始，介紹你的好房子。" },
  { id: "rent", title: "租金資訊", icon: "rent", description: "清楚列出費用，讓租屋更安心。" },
  { id: "contact", title: "房東聯絡資料", icon: "contact", description: "留下方便聯繫的方式與時間。" },
  { id: "equipment", title: "設備與家具", icon: "equipment", description: "選取房源提供的設備與家具，可複選。" },
  { id: "conditions", title: "租屋條件", icon: "check", description: "讓租客了解適合這個家的生活方式。" },
  { id: "living", title: "生活機能", icon: "neighborhood", description: "以下資訊由房東自行填寫，尚未經系統驗證。" },
  { id: "description", title: "房源描述", icon: "description", description: "寫下空間特色與想補充的小細節。" },
  { id: "photos", title: "房源照片", icon: "photos", description: "用清楚明亮的照片，呈現家的樣子。" },
] as const;
const inputClass = "aria-[invalid=true]:border-red-300 input mt-2 h-11 rounded-xl border-forest/15 shadow-none";
const rentIncludesOptions = ["水費", "電費", "管理費", "網路", "第四台", "瓦斯費", "清潔費"];
function cityForDistrict(district: string): keyof typeof cityDistricts {
  return cityDistricts.新北市.includes(district) ? "新北市" : "台北市";
}
const transitTypes = { mrt: "捷運站", bus: "公車站", train: "火車站" };
type NearbyTransit = { type: keyof typeof transitTypes; station_name: string };

function FormIcon({ name, className = "h-5 w-5" }: { name: string; className?: string }) {
  const paths: Record<string, string> = {
    home: "m3 10 9-7 9 7M5 9v11h14V9M9 20v-7h6v7",
    rent: "M3 6h18v14H3zM3 10h18M15 14h3M7 3v3M17 3v3",
    contact: "M20 21v-2a5 5 0 0 0-5-5H9a5 5 0 0 0-5 5v2M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0",
    equipment: "M4 3h16v18H4zM4 8h16M8 5h1M12 5h1M16 14a4 4 0 1 1-8 0 4 4 0 0 1 8 0",
    furniture: "M5 11V6a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v5M3 10h3v6h12v-6h3v10H3zM6 20v1M18 20v1",
    check: "m5 12 4 4L19 6",
    neighborhood: "M12 22s8-7 8-13a8 8 0 1 0-16 0c0 6 8 13 8 13M15 9a3 3 0 1 1-6 0 3 3 0 0 1 6 0",
    description: "M5 3h14v18H5zM9 8h6M9 12h6M9 16h4",
    photos: "M3 4h18v16H3zM3 16l5-5 4 4 3-3 6 6M16 8h.01",
    transport: "M5 16V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v11H5zM5 10h14M8 13h.01M16 13h.01M8 16l-3 5M16 16l3 5M7 19h10",
    bus: "M5 18V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v13H5zM5 11h14M8 15h.01M16 15h.01M7 18v3M17 18v3M3 7v3M21 7v3",
    store: "M4 10v11h16V10M3 10l2-7h14l2 7H3zM5 6h14M8 21v-7h8v7",
    school: "M3 21V10h18v11H3zM7 10V6l5-3 5 3v4M10 21v-5h4v5M6 13h1M17 13h1M12 6v2",
    park: "m8 3-5 8h3l-4 6h12l-4-6h3L8 3zM8 17v4M17 21v-4M17 17a4 4 0 1 0-3-6",
    hospital: "M4 21V5h16v16H4zM9 21v-5h6v5M12 8v5M9.5 10.5h5",
    shopping: "M4 8h16l-1 13H5L4 8zM8 8V6a4 4 0 0 1 8 0v2",
    hint: "M9 18h6M10 21h4M9 15c0-2-4-3-4-7a7 7 0 0 1 14 0c0 4-4 5-4 7H9zM12 1v1M2 6l2 1M22 6l-2 1",
    upload: "M12 16V3m-5 5 5-5 5 5M4 15v6h16v-6",
  };
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className={className} aria-hidden="true"><path d={paths[name] ?? paths.home} /></svg>;
}

function FormSection({ id, children }: { id: typeof sections[number]["id"]; children: ReactNode }) {
  const section = sections.find((item) => item.id === id)!;
  return <section id={`landlord-${id}`} aria-labelledby={`landlord-${id}-title`} className="scroll-mt-28 space-y-6 rounded-2xl border border-forest/10 bg-white p-5 shadow-[0_4px_24px_-16px_rgba(18,61,44,0.22)] sm:p-7 dark:border-night-border dark:bg-night-card">
    <div className="flex items-start gap-3 border-b border-forest/10 pb-5 dark:border-night-border">
      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-forest/5 text-forest dark:bg-white/10 dark:text-cream"><FormIcon name={section.icon} /></span>
      <div><h3 id={`landlord-${id}-title`} className="text-xl font-semibold text-forest dark:text-cream"><span aria-hidden="true">{sections.indexOf(section) + 1}. </span>{section.title}</h3><p className="mt-1 text-xs leading-5 text-slate-500 dark:text-slate-400">{section.description}</p></div>
    </div>
    {children}
  </section>;
}

function SelectionTile({ label, checked, onChange, icon, stacked = false }: { label: string; checked: boolean; onChange: (checked: boolean) => void; icon: string; stacked?: boolean }) {
  return <label className={`relative flex cursor-pointer items-center rounded-xl border text-sm transition focus-within:ring-2 focus-within:ring-forest/40 ${stacked ? "min-h-24 flex-col justify-center gap-2 px-2 py-4 text-center" : "min-h-12 gap-2 px-3 py-3"} ${checked ? "border-forest/60 bg-emerald-50 text-forest dark:border-emerald-500 dark:bg-emerald-950 dark:text-cream" : "border-slate-200 bg-white text-slate-600 hover:border-forest/40 dark:border-night-border dark:bg-night-soft dark:text-slate-300"}`}>
    <input type="checkbox" className="peer sr-only" checked={checked} onChange={(e) => onChange(e.target.checked)} />
    <FormIcon name={icon} className={stacked ? "h-7 w-7" : "h-[18px] w-[18px] shrink-0 opacity-70"} /><span className={stacked ? "" : "flex-1"}>{label}</span>
    <span aria-hidden="true" className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full border ${stacked ? "absolute right-2 top-2" : ""} ${checked ? "border-forest bg-forest text-white" : stacked ? "invisible" : "border-slate-300"}`}>{checked && <FormIcon name="check" className="h-3 w-3" />}</span>
  </label>;
}

let openLandlordDialogs = 0;
let previousBodyOverflow = "";

function LandlordDialog({ title, onClose, children, footer, compact = false }: { title: string; onClose: () => void; children: ReactNode; footer?: ReactNode; compact?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog?.isConnected) return;
    if (!dialog.open) dialog.showModal();
    if (openLandlordDialogs++ === 0) previousBodyOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      if (dialog.open) dialog.close();
      if (--openLandlordDialogs === 0) document.body.style.overflow = previousBodyOverflow;
    };
  }, []);
  return <dialog ref={ref} aria-label={title} onCancel={(event) => { event.preventDefault(); onClose(); }} onClick={(event) => { if (event.target === event.currentTarget) onClose(); }} className={`m-auto max-h-[94dvh] w-[calc(100%_-_1rem)] ${compact ? "max-w-lg" : "max-w-5xl"} overflow-hidden rounded-2xl border-0 bg-cream-card p-0 text-forest shadow-2xl backdrop:bg-forest/50 backdrop:backdrop-blur-sm dark:bg-night-card dark:text-cream`}>
    <div className="flex max-h-[94dvh] flex-col">
      <header className="flex shrink-0 items-center justify-between gap-3 border-b border-forest/10 px-5 py-4 sm:px-7 dark:border-night-border"><h2 className="text-xl font-semibold">{title}</h2><button type="button" aria-label={`關閉${title}`} onClick={onClose} className="flex h-10 w-10 items-center justify-center rounded-full text-2xl text-slate-500 hover:bg-forest/5">×</button></header>
      <div className="min-h-0 space-y-5 overflow-y-auto overscroll-contain p-5 sm:p-7">{children}</div>
      {footer && <footer className="flex shrink-0 flex-wrap justify-end gap-3 border-t border-forest/10 bg-white px-5 py-4 sm:px-7 dark:border-night-border dark:bg-night-card">{footer}</footer>}
    </div>
  </dialog>;
}

function BatchActions({ onSelect, onClear }: { onSelect: () => void; onClear: () => void }) {
  return <div className="mb-3 flex gap-3 text-xs"><button type="button" className="font-medium text-forest underline-offset-4 hover:underline dark:text-cream" onClick={onSelect}>全選</button><span className="text-slate-200" aria-hidden="true">／</span><button type="button" className="text-slate-500 underline-offset-4 hover:underline" onClick={onClear}>全部清除</button></div>;
}
const numberFields = [
  { name: "floor", label: "出租樓層", min: 1, max: 100 },
  { name: "total_floor", label: "建築總樓層", min: 1, max: 100 },
  { name: "area_ping", label: "坪數", min: 0.01, max: 500, step: "0.01" },
  { name: "bedrooms", label: "房間數", min: 0, max: 30 },
  { name: "living_rooms", label: "客廳數", min: 0, max: 30 },
  { name: "bathrooms", label: "衛浴數", min: 0, max: 30 },
  { name: "balcony_count", label: "陽台數", min: 0, max: 20 },
  { name: "rent", label: "月租金（元）", min: 1, max: 10000000 },
  { name: "deposit", label: "押金（金額／元）", min: 0, max: 100000000 },
  { name: "management_fee", label: "管理費（元／月）", min: 0, max: 10000000 },
  { name: "rental_period_months", label: "最短租期（月）", min: 1, max: 120 },
] as const;
type NumericKey = typeof numberFields[number]["name"] | "kind";
type FormValues = Record<NumericKey, string> & {
  request_key: string; title: string; city: keyof typeof cityDistricts; district: string; address: string; facilities: string[];
  has_elevator: boolean; cooking_allowed: boolean; pet_allowed: boolean; rental_subsidy: boolean;
  description: string; additional_notes: string;
  contact_name: string; contact_phone: string; contact_role: "landlord" | "agent"; contact_hours: string;
  living_amenities: string[]; living_notes: string; nearby_transit: NearbyTransit[];
  rent_includes: string[]; water_fee_method: string | null; electricity_fee_method: string | null; publish_contact: boolean;
};
type Photo = { id: string; url: string; file?: File; sort_order?: number; };
type Listing = {
  house_id: number; status: "unpublished" | "published" | "withdrawn";
  updated_at: string;
  analysis_status: "pending" | "done" | "failed";
  form: Omit<FormValues, NumericKey> & Omit<Record<NumericKey, number>, "total_floor"> & { total_floor: number | null; image_order: string[]; };
  images: { sort_order: number; url: string; }[];
};
type EquipmentReview = {
  house_id: number; analysis_status: "pending" | "done" | "failed"; analysis_enabled: boolean;
  options: string[]; listing_facilities: string[]; detected_facilities: string[];
  confirmed_facilities: string[] | null; review_status: "unconfirmed" | "confirmed" | "stale";
  snapshot: string; message: string | null;
  images: { sort_order: number; url: string; status: "pending" | "done" | "failed";
    detections: { label: string; confidence: number; box: number[] }[]; }[];
};
type Config = { enabled: boolean; environment_enabled?: boolean; nsfw_enabled?: boolean; max_images: number; max_image_bytes: number; max_total_bytes: number; image_types: string[]; };
type ListingSummary = Pick<Listing, "house_id" | "status" | "analysis_status" | "images"> & {
  form: Pick<Listing["form"], "title" | "district" | "rent">;
};
const publicationLabels = { unpublished: "未上架", published: "已上架", withdrawn: "已下架" };
const analysisLabels = { pending: "待分析", done: "分析完成", failed: "分析失敗" };
const defaults: Config = { enabled: false, max_images: 20, max_image_bytes: 5 * 1024 * 1024, max_total_bytes: 30 * 1024 * 1024, image_types: ["image/jpeg", "image/png", "image/webp"] };

function newRequestKey(): string {
  // 區網 HTTP 預覽可能沒有 randomUUID；getRandomValues 不限安全來源。
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  const hex = Array.from(bytes, (value) => value.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

function blankForm(): FormValues {
  return {
    request_key: newRequestKey(), title: "", kind: "2", city: "台北市", district: "大安區", address: "",
    floor: "", total_floor: "", area_ping: "", bedrooms: "0", living_rooms: "0", bathrooms: "1", balcony_count: "0",
    has_elevator: false, rent: "", deposit: "0", management_fee: "0", rental_period_months: "12",
    facilities: [], cooking_allowed: false, pet_allowed: false, rental_subsidy: false, description: "", additional_notes: "",
    contact_name: "", contact_phone: "", contact_role: "landlord", contact_hours: "",
    living_amenities: [], living_notes: "", nearby_transit: [],
    rent_includes: [], water_fee_method: null, electricity_fee_method: null, publish_contact: false,
  };
}

export default function LandlordPage() {
  const loggedIn = useLoggedIn();
  const [config, setConfig] = useState<Config>(defaults);
  const [form, setForm] = useState<FormValues>(blankForm);
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [listings, setListings] = useState<ListingSummary[]>([]);
  const [editing, setEditing] = useState<number | null>(null);
  const [editVersion, setEditVersion] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [photoSafetyMessage, setPhotoSafetyMessage] = useState("");
  const [photoSafetyReviewing, setPhotoSafetyReviewing] = useState(false);
  const { toast, showToast: setMessage } = useToast();
  const [addressParts, setAddressParts] = useState<AddressParts>(emptyAddress);
  const [originalAddress, setOriginalAddress] = useState<string | null>(null);
  const [rawAddress, setRawAddress] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [validated, setValidated] = useState(false);
  const formRef = useRef<HTMLFormElement>(null);
  const [showForm, setShowForm] = useState(true);
  const [confirmation, setConfirmation] = useState<string | null>(null);
  const confirmResolve = useRef<((value: boolean) => void) | null>(null);
  function askConfirmation(text: string): Promise<boolean> {
    confirmResolve.current?.(false);
    setConfirmation(text);
    return new Promise((resolve) => { confirmResolve.current = resolve; });
  }
  function answerConfirmation(value: boolean) {
    confirmResolve.current?.(value); confirmResolve.current = null; setConfirmation(null);
  }
  const [reviewHouseId, setReviewHouseId] = useState<number | null>(null);
  const [review, setReview] = useState<EquipmentReview | null>(null);
  const [reviewFacilities, setReviewFacilities] = useState<string[]>([]);
  const [reviewSnapshot, setReviewSnapshot] = useState("");
  const [reviewLoading, setReviewLoading] = useState(false);
  const [reviewSaving, setReviewSaving] = useState(false);
  const [reviewError, setReviewError] = useState("");
  const { toast: reviewMessage, showToast: setReviewMessage } = useToast();
  const [reviewRefresh, setReviewRefresh] = useState(0);
  const [photoIndex, setPhotoIndex] = useState<number | null>(null);
  const [reviewStatuses, setReviewStatuses] = useState<Record<number, string>>({});
  const leavingConfirmed = useRef(false);
  const formBaseline = useRef(JSON.stringify({ form, photos: [] }));
  const formDirty = JSON.stringify({ form, photos: photos.map((photo) => photo.id) }) !== formBaseline.current;
  const reviewDirty = useRef(false);
  const reviewGeneration = useRef(0);
  const previewUrls = useRef(new Set<string>());
  const [activeSection, setActiveSection] = useState<typeof sections[number]["id"]>("basic");

  useEffect(() => {
    const beforeUnload = (event: BeforeUnloadEvent) => {
      if (leavingConfirmed.current || (!formDirty && !reviewDirty.current)) return;
      event.preventDefault(); event.returnValue = "";
    };
    const guardLink = (event: MouseEvent) => {
      if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      const link = (event.target as Element).closest?.("a[href]") as HTMLAnchorElement | null;
      if (!link || link.target === "_blank" || link.hasAttribute("download")) return;
      const target = new URL(link.href, window.location.href);
      if (target.pathname === window.location.pathname && target.search === window.location.search) return;
      if (formDirty || reviewDirty.current) {
        event.preventDefault(); event.stopPropagation();
        void askConfirmation("有未儲存的修改，確定要離開嗎？").then((leave) => { if (leave) { leavingConfirmed.current = true; window.location.assign(target.href); } });
      }
    };
    window.addEventListener("beforeunload", beforeUnload);
    document.addEventListener("click", guardLink, true);
    return () => { window.removeEventListener("beforeunload", beforeUnload); document.removeEventListener("click", guardLink, true); };
  }, [formDirty]);

  async function closeReview() {
    if (reviewSaving || (reviewDirty.current && !await askConfirmation("設備有未儲存的修改，確定要捨棄嗎？"))) return;
    reviewGeneration.current += 1;
    reviewDirty.current = false;
    setPhotoIndex(null); setReviewHouseId(null);
  }

  useEffect(() => {
    if (!loggedIn) return;
    function updateActiveSection() {
      const visible = sections.filter((section) => {
        const rect = document.getElementById(`landlord-${section.id}`)?.getBoundingClientRect();
        return rect && rect.height > 0 && rect.top <= Math.max(160, window.innerHeight * 0.45);
      });
      const atBottom = window.scrollY > 0 && window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 8;
      setActiveSection(atBottom ? "photos" : visible.at(-1)?.id ?? "basic");
    }
    updateActiveSection();
    window.addEventListener("scroll", updateActiveSection, { passive: true });
    window.addEventListener("resize", updateActiveSection);
    return () => {
      window.removeEventListener("scroll", updateActiveSection);
      window.removeEventListener("resize", updateActiveSection);
    };
  }, [loggedIn]);

  function numberValid(name: typeof numberFields[number]["name"]) {
    if (name === "total_floor" && form[name].trim() === "") return true;
    const field = numberFields.find((item) => item.name === name)!;
    const value = Number(form[name]);
    return form[name].trim() !== "" && Number.isFinite(value) && (name === "area_ping" ? value > 0 : value >= field.min) && value <= field.max && (name === "area_ping" || Number.isInteger(value));
  }
  const contactPhone = form.contact_phone.replace(/[\s()\-]/g, "").replace(/^\+886/, "0");
  const completed = {
    basic: !!form.title.trim() && !!form.address.trim() && numberFields.slice(0, 7).every((field) => numberValid(field.name)) && (!form.total_floor || Number(form.floor) <= Number(form.total_floor)),
    rent: form.rent_includes.length > 0 && numberFields.slice(7).every((field) => numberValid(field.name)),
    contact: !!form.contact_name.trim() && /^(?:09[0-9]{8}|0[2-8][0-9]{7,8})$/.test(contactPhone),
    equipment: form.facilities.length > 0,
    conditions: form.cooking_allowed || form.pet_allowed || form.rental_subsidy,
    living: (form.living_amenities.length > 0 || !!form.living_notes.trim() || form.nearby_transit.length > 0) && form.nearby_transit.every((stop) => !!stop.station_name.trim()),
    description: !!form.description.trim(),
    photos: photos.length > 0,
  };
  const completedCount = Object.values(completed).filter(Boolean).length;

  useEffect(() => {
    api<Config>("/api/landlord/config").then(setConfig).catch(() => setError("無法取得房東功能設定，暫不開放儲存。"));
    const urls = previewUrls.current;
    return () => { urls.forEach((url) => URL.revokeObjectURL(url)); };
  }, []);

  useEffect(() => {
    if (!loggedIn || !config.enabled) return;
    api<{ items: ListingSummary[]; }>("/api/landlord/listings").then((data) => setListings(data.items)).catch((e) => setError(e.message));
  }, [loggedIn, config.enabled]);

  async function openReview(id: number) {
    if (reviewDirty.current && !await askConfirmation("設備有未儲存的修改，確定要捨棄嗎？")) return;
    setPhotoIndex(null);
    reviewGeneration.current += 1;
    reviewDirty.current = false;
    setReviewHouseId(id); setReview(null); setReviewSnapshot("");
    setReviewFacilities([]); setReviewError(""); setReviewMessage("");
    setReviewRefresh((value) => value + 1);
  }

  useEffect(() => {
    if (reviewHouseId === null || !loggedIn || !config.enabled || reviewSaving) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let controller: AbortController | undefined;
    const started = Date.now();
    setReviewLoading(true);
    async function loadReview() {
      controller = new AbortController();
      const timeout = setTimeout(() => controller?.abort(), 15000);
      try {
        const result = await api<EquipmentReview>(`/api/landlord/listings/${reviewHouseId}/equipment-review`, { signal: controller.signal });
        if (cancelled) return;
        setReview(result);
        setReviewStatuses((current) => ({ ...current, [result.house_id]: result.review_status }));
        setListings((current) => current.map((item) => item.house_id === result.house_id ? { ...item, analysis_status: result.analysis_status } : item));
        if (!reviewDirty.current) {
          setReviewFacilities(result.confirmed_facilities ?? [...new Set([...result.listing_facilities, ...result.detected_facilities])]);
          setReviewSnapshot(result.snapshot);
        }
        if (result.analysis_status === "pending" && result.analysis_enabled) {
          if (Date.now() - started < 120000) timer = setTimeout(loadReview, 2500);
          else setReviewError("分析仍在處理中，已停止自動等待；可稍後重新讀取，或手動確認設備。");
        }
      } catch (error) {
        if (!cancelled) setReviewError(controller.signal.aborted ? "設備資料讀取逾時，請稍後重新讀取。" : (error as Error).message);
      } finally {
        clearTimeout(timeout);
        if (!cancelled) setReviewLoading(false);
      }
    }
    void loadReview();
    return () => { cancelled = true; controller?.abort(); if (timer) clearTimeout(timer); };
  }, [reviewHouseId, loggedIn, config.enabled, reviewRefresh, reviewSaving]);

  async function saveReview() {
    if (!review || !config.enabled || reviewSaving || reviewSnapshot !== review.snapshot) return;
    const generation = reviewGeneration.current;
    setReviewSaving(true); setReviewError(""); setReviewMessage("");
    try {
      const result = await api<EquipmentReview>(`/api/landlord/listings/${review.house_id}/equipment-review`, {
        method: "PUT", body: JSON.stringify({ facilities: reviewFacilities, snapshot: reviewSnapshot }),
      });
      if (generation !== reviewGeneration.current) return;
      reviewDirty.current = false;
      setReview(result); setReviewFacilities(result.confirmed_facilities ?? []); setReviewSnapshot(result.snapshot);
      setReviewStatuses((current) => ({ ...current, [result.house_id]: result.review_status }));
      setMessage("設備確認結果已儲存，刊登狀態維持不變。");
      reviewGeneration.current += 1;
      setPhotoIndex(null); setReviewHouseId(null);
    } catch (error) {
      if (generation === reviewGeneration.current) setReviewError((error as Error).message);
    } finally { setReviewSaving(false); }
  }

  function clearPhotos() {
    previewUrls.current.forEach((url) => URL.revokeObjectURL(url));
    previewUrls.current.clear();
    setPhotos([]);
  }

  function reset() {
    const next = blankForm();
    formBaseline.current = JSON.stringify({ form: next, photos: [] });
    clearPhotos(); setForm(next); setEditing(null); setEditVersion(null); setError(""); setPhotoSafetyMessage("");
    setAddressParts(emptyAddress()); setOriginalAddress(null); setRawAddress(false); setFieldErrors({}); setValidated(false);
  }

  function selectPhotos(files: FileList | null) {
    if (!files) return;
    const selected = Array.from(files);
    setPhotoSafetyMessage("");
    if (photos.length + selected.length > config.max_images) { setError(`最多只能上傳 ${config.max_images} 張照片，目前已有 ${photos.length} 張，本次選取 ${selected.length} 張，請減少 ${photos.length + selected.length - config.max_images} 張後再上傳。`); return; }
    if (selected.some((file) => !config.image_types.includes(file.type) || file.size === 0 || file.size > config.max_image_bytes)) {
      setError("照片僅支援 JPEG、PNG、WebP，每張不得超過 5 MB。"); return;
    }
    if ([...photos.flatMap((photo) => photo.file ? [photo.file] : []), ...selected].reduce((sum, file) => sum + file.size, 0) > config.max_total_bytes) {
      setError("本次上傳照片總大小不得超過 30 MB。"); return;
    }
    setError("");
    setPhotos((current) => [...current, ...selected.map((file) => {
      const url = URL.createObjectURL(file); previewUrls.current.add(url);
      return { id: url, url, file };
    })]);
  }

  function removePhoto(photo: Photo) {
    setPhotoSafetyMessage("");
    if (photo.file) { URL.revokeObjectURL(photo.url); previewUrls.current.delete(photo.url); }
    setPhotos((current) => current.filter((item) => item.id !== photo.id));
  }

  async function edit(id: number) {
    if (formDirty && !await askConfirmation("表單有未儲存的修改，確定要離開嗎？")) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const listing = await api<Listing>(`/api/landlord/listings/${id}`);
      clearPhotos();
      const { image_order: _order, ...values } = listing.form;
      const numbers = Object.fromEntries(["kind", ...numberFields.map((field) => field.name)].map((key) => [key, values[key as NumericKey] == null ? "" : String(values[key as NumericKey])])) as Record<NumericKey, string>;
      // 後端通常已拆開地址；若收到完整地址，只移除可確定相符的前綴。
      const address = values.address.replace(new RegExp(`^(?:台北市|臺北市|新北市)${values.district}`), "");
      const next = { ...values, ...numbers, city: cityForDistrict(values.district), address, nearby_transit: values.nearby_transit ?? [],
        rent_includes: values.rent_includes?.length ? values.rent_includes : ["無"], water_fee_method: values.water_fee_method ?? null, electricity_fee_method: values.electricity_fee_method ?? null, publish_contact: values.publish_contact ?? false };
      const nextPhotos = listing.images.map((photo) => ({ ...photo, id: `existing:${photo.sort_order}` }));
      formBaseline.current = JSON.stringify({ form: next, photos: nextPhotos.map((photo) => photo.id) });
      setForm(next); setPhotos(nextPhotos);
      setPhotoSafetyMessage("");
      setEditing(id); setEditVersion(listing.updated_at); setShowForm(true); setFieldErrors({}); setValidated(false);
      const parts = splitAddress(address);
      setAddressParts(parts ?? emptyAddress()); setRawAddress(!parts); setOriginalAddress(parts ? null : address);
      window.scrollTo?.({ top: 0, behavior: "smooth" });
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  async function setPublication(id: number, publish: boolean) {
    if (busy || !config.enabled || !await askConfirmation(publish ? "確定要發布這筆房源嗎？發布後，房客將可以在搜尋結果中看到這筆房源。" : "確定要下架這筆房源嗎？下架後，房客將無法在搜尋結果中看到這筆房源，之後仍可重新發布。")) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const result = await api<ListingSummary>(`/api/landlord/listings/${id}/${publish ? "publish" : "withdraw"}`, { method: "POST" });
      setListings((current) => current.map((item) => item.house_id === id ? result : item));
      setMessage(publish ? "房源已上架。" : "房源已下架。");
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  async function submit(event: FormEvent) {
    event.preventDefault(); setError(""); setMessage("");
    if (!config.enabled) { setError("目前尚未開放儲存，未送出任何房源或圖片。"); return; }
    if (busy) return;
    const errors = validateFields();
    setValidated(true); setFieldErrors(errors);
    if (Object.keys(errors).length) {
      setError("請檢查下方標示的欄位。");
      const first = formRef.current?.querySelector<HTMLElement>(`[data-field="${Object.keys(errors)[0]}"]`);
      first?.scrollIntoView?.({ behavior: "smooth", block: "center" }); first?.focus();
      return;
    }
    const body = new FormData();
    let nextIndex = 0;
    const image_order = photos.map((photo) => {
      if (!photo.file) return `existing:${photo.sort_order}`;
      body.append("files", photo.file);
      return `new:${nextIndex++}`;
    });
    body.append("payload", JSON.stringify({
      ...form, ...Object.fromEntries(["kind", ...numberFields.map((field) => field.name)].map((key) => [key, key === "total_floor" && form.total_floor.trim() === "" ? null : Number(form[key as NumericKey])])), image_order,
    }));
    setBusy(true); setPhotoSafetyMessage("");
    setPhotoSafetyReviewing(!!config.nsfw_enabled && photos.some((photo) => !!photo.file));
    try {
      const result = await api<ListingSummary>(editing ? `/api/landlord/listings/${editing}` : "/api/landlord/listings", {
        method: editing ? "PUT" : "POST", body,
        ...(editing && editVersion ? { headers: { "If-Match": `"${editVersion}"` } } : {}),
      });
      setListings((current) => [result, ...current.filter((item) => item.house_id !== result.house_id)]);
      reset();
      setShowForm(false);
      setMessage("房源儲存成功！");
      window.scrollTo?.({ top: 0, behavior: "smooth" });
    } catch (e) {
      const message = (e as Error).message;
      if (message.includes("安全審核") || message.includes("審核服務暫時無法使用")) {
        setPhotoSafetyMessage(message);
        requestAnimationFrame(() => document.getElementById("landlord-photos")?.scrollIntoView?.({ behavior: "smooth", block: "center" }));
      } else setError(message === NETWORK_ERROR || ((e as { status?: number }).status ?? 0) >= 500
        ? "連線中斷，儲存結果尚未確認。請先查看我的房源；新增重試請保留目前表單，編輯請重新開啟確認，勿另建相同房源。"
        : message);
    } finally { setBusy(false); setPhotoSafetyReviewing(false); }
  }

  function validateFields(): Record<string, string> {
    const errors: Record<string, string> = {};
    for (const [key, label, max] of [["title", "房源標題", 100], ["contact_name", "聯絡人姓名／稱呼", 100], ["description", "房源特色", 10000]] as const) {
      if (key !== "description" && !form[key].trim()) errors[key] = `請填寫${label}。`;
      else if (form[key].trim().length > max) errors[key] = `${label}最多 ${max} 字。`;
    }
    if (!rawAddress) {
      if (!addressParts.road.trim()) errors.road = "請填寫路／街。";
      if (!addressParts.number.trim()) errors.number = "請填寫門牌號碼。";
    }
    if (rawAddress && !form.address.trim()) errors.address = "請填寫地址。";
    else if (form.address.length > 200) errors[rawAddress ? "address" : "road"] = "完整地址最多 200 字。";
    if (!form.rent_includes.length) errors.rent_includes = "租金包含為必選項目，請至少選擇一項。";
    if (!cityDistricts[form.city]?.includes(form.district)) errors.district = "請選擇縣市所屬的行政區。";
    for (const field of numberFields) {
      if (!numberValid(field.name)) errors[field.name] = `請填寫${field.label}，範圍為 ${field.min}～${field.max}${field.name === "area_ping" ? "" : "，須為整數"}。`;
    }
    if (form.total_floor.trim() && numberValid("floor") && numberValid("total_floor") && Number(form.floor) > Number(form.total_floor)) errors.floor = "出租樓層不能高於建築總樓層。";
    if (!/^(?:09[0-9]{8}|0[2-8][0-9]{7,8})$/.test(contactPhone)) errors.contact_phone = "請輸入有效的台灣手機或市話，可含 +886、空白、括號或連字號。";
    form.nearby_transit.forEach((stop, index) => { if (!stop.station_name.trim()) errors[`station-${index}`] = "請填寫每筆交通站名，或移除不需要的站點。"; });
    if (!photos.length) errors.photos = "至少選擇一張照片才能提交。";
    else if (photos.length > config.max_images) errors.photos = `最多只能上傳 ${config.max_images} 張照片。`;
    return errors;
  }
  useEffect(() => {
    if (validated) setFieldErrors(validateFields());
  // 只在表單資料改變時重新檢查，不因錯誤狀態更新而重複執行。
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [form, photos, addressParts, rawAddress, validated]);
  function fieldProps(name: string) {
    return { "data-field": name, "aria-invalid": !!fieldErrors[name], "aria-describedby": fieldErrors[name] ? `error-${name}` : undefined };
  }
  function fieldError(name: string) {
    return fieldErrors[name] ? <span id={`error-${name}`} className="mt-1 block text-xs text-red-700 dark:text-red-300">{fieldErrors[name]}</span> : null;
  }
  const requiredMark = <span aria-hidden="true" className="mr-1 text-red-600">*</span>;
  async function leaveForm() {
    if (busy || (formDirty && !await askConfirmation("表單有未儲存的修改，確定要捨棄嗎？"))) return;
    reset(); setShowForm(false);
  }

  function facilityCheckboxes(values: Record<string, string>) {
    return Object.entries(values).map(([key, label]) => (
      <SelectionTile key={key} label={label} icon={key in furniture ? "furniture" : "equipment"} checked={form.facilities.includes(key)} onChange={(checked) => setForm({ ...form, facilities: checked ? [...form.facilities, key] : form.facilities.filter((item) => item !== key) })} />
    ));
  }

  function toggleRentInclude(item: string, checked: boolean) {
    setForm((current) => ({ ...current,
      rent_includes: checked ? [...new Set([...current.rent_includes.filter((value) => value !== "無"), item])] : current.rent_includes.filter((value) => value !== item),
      management_fee: item === "管理費" && checked ? "0" : current.management_fee,
      water_fee_method: item === "水費" && checked ? null : current.water_fee_method,
      electricity_fee_method: item === "電費" && checked ? null : current.electricity_fee_method,
    }));
  }

  async function shareListing(listing: ListingSummary) {
    if (listing.status !== "published") return;
    try {
      await navigator.clipboard.writeText(new URL(`/listing/${listing.house_id}`, window.location.origin).href);
      setMessage("連結已複製");
    } catch { setError("無法複製連結，請確認瀏覽器已允許剪貼簿存取。"); }
  }

  function batchFacilities(values: Record<string, string>, select: boolean) {
    const keys = Object.keys(values);
    setForm((current) => ({ ...current, facilities: select
      ? [...new Set([...current.facilities, ...keys])]
      : current.facilities.filter((key) => !keys.includes(key)) }));
  }

  function numericField(field: typeof numberFields[number]) {
    const increment = field.name === "area_ping" ? 0.5 : ["rent", "deposit"].includes(field.name) ? 1000 : field.name === "management_fee" ? 100 : 1;
    const adjust = (direction: number) => setForm((current) => {
      const value = Number(current[field.name] || 0);
      if (!Number.isFinite(value)) return current;
      return { ...current, [field.name]: String(Math.min(field.max, Math.max(field.min, Number((value + direction * increment).toFixed(2))))) };
    });
    return <div key={field.name} className="min-w-0 text-sm"><label htmlFor={`field-${field.name}`}>{field.name !== "total_floor" && requiredMark}{field.label}{field.name === "total_floor" && "（選填）"}</label>
      <div className={`mt-2 flex h-11 overflow-hidden rounded-xl border ${fieldErrors[field.name] ? "border-red-300" : "border-forest/15"} bg-white focus-within:ring-2 focus-within:ring-forest/30 dark:bg-night-soft`}>
        <button type="button" aria-label={`減少${field.label}`} disabled={field.name === "management_fee" && form.rent_includes.includes("管理費")} onClick={() => adjust(-1)} className="w-10 shrink-0 text-lg text-forest/70 hover:bg-forest/5 dark:text-cream">−</button>
        <input id={`field-${field.name}`} aria-label={field.label} {...fieldProps(field.name)} type="number" inputMode={field.name === "area_ping" ? "decimal" : "numeric"} className="min-w-0 flex-1 border-0 bg-transparent px-1 text-center tabular-nums outline-none [appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none" required={field.name !== "total_floor"} disabled={field.name === "management_fee" && form.rent_includes.includes("管理費")} min={field.min} max={field.max} step={"step" in field ? field.step : "1"} value={form[field.name]} onChange={(event) => setForm({ ...form, [field.name]: event.target.value })} />
        <button type="button" aria-label={`增加${field.label}`} disabled={field.name === "management_fee" && form.rent_includes.includes("管理費")} onClick={() => adjust(1)} className="w-10 shrink-0 text-lg text-forest/70 hover:bg-forest/5 dark:text-cream">＋</button>
      </div>{fieldError(field.name)}
    </div>;
  }

  return <MemberPage title="房東專區" description="整理你的房源資料與照片，讓下一段生活從這裡開始。">
    {!loggedIn ? <LoginGate message="登入後即可管理自己的房源。" headingLevel={2} /> : <div className="space-y-6 pb-10">
      {!config.enabled && <p role="status" className="card p-4 text-sm text-forest dark:text-cream">目前尚未開放儲存。你可以先填寫表單、選擇照片與預覽，資料不會送出。</p>}
      {error && <p role="alert" className="sticky top-24 z-30 rounded-xl border border-red-100 bg-red-50 p-4 text-sm text-red-800 dark:bg-red-950 dark:text-red-200">{error}</p>}
      <Toast message={toast} variant="brand" />
      {confirmation && <LandlordDialog compact title="請確認" onClose={() => answerConfirmation(false)} footer={<><button type="button" autoFocus className="btn btn-ghost" onClick={() => answerConfirmation(false)}>取消</button><button type="button" className="btn btn-primary" onClick={() => answerConfirmation(true)}>確認</button></>}><p className="max-w-xl leading-7">{confirmation}</p></LandlordDialog>}
      {editing === null && <section aria-labelledby="my-listings-title" className="space-y-5">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div><p className="mb-1 text-xs font-medium tracking-widest text-forest/50 dark:text-cream/50">給好房子，找到下一位主人</p><h2 id="my-listings-title" className="text-2xl font-semibold text-forest dark:text-cream">我的房源 <span className="ml-1 text-base font-normal text-slate-400">{listings.length}</span></h2></div>
          <button type="button" className="btn btn-primary min-h-11 gap-2 px-5" disabled={busy} onClick={async () => { if (!formDirty || await askConfirmation("表單有未儲存的修改，確定要捨棄嗎？")) { reset(); setShowForm(true); requestAnimationFrame(() => document.getElementById("landlord-basic")?.scrollIntoView?.({ behavior: "smooth", block: "start" })); } }}><span aria-hidden="true">＋</span>新增房源</button>
        </div>
        {!listings.length && <div className="card flex flex-col items-center gap-3 px-5 py-8 text-center sm:flex-row sm:justify-center sm:text-left"><img src="/home/cat-peek.webp" alt="" width={800} height={476} className="h-24 w-40 object-contain" /><div><h3 className="font-semibold">好房子，從這裡開始</h3><p className="mt-2 text-sm text-slate-500">{config.enabled ? "目前沒有自己的房源，填寫下方表單，建立你的第一個好窩。" : "功能開放後，這裡會顯示你刊登的房源。"}</p></div></div>}
        <div className="grid gap-4 xl:grid-cols-2">{listings.map((listing) => {
          const cover = [...listing.images].sort((a, b) => a.sort_order - b.sort_order)[0];
          return <article key={listing.house_id} aria-label={listing.form.title} className="grid min-w-0 overflow-hidden rounded-2xl border border-forest/10 bg-white shadow-sm sm:grid-cols-[10rem_minmax(0,1fr)] dark:border-night-border dark:bg-night-card">
            <button type="button" aria-label={`編輯${listing.form.title}`} onClick={() => edit(listing.house_id)} disabled={!config.enabled || reviewSaving} className="relative min-h-40 overflow-hidden bg-forest/5 sm:h-full">
              {cover ? <img src={cover.url} alt={`${listing.form.title}封面`} className="aspect-[16/10] h-full w-full object-cover sm:absolute sm:inset-0" /> : <span className="flex h-full min-h-40 items-center justify-center text-forest/30"><FormIcon name="home" className="h-12 w-12" /></span>}
              <span className="absolute bottom-3 right-3 rounded-full bg-black/50 px-2.5 py-1 text-xs text-white">{listing.images.length} 張照片</span>
            </button>
            <div className="flex min-w-0 flex-col gap-3 p-5">
              <div className="flex flex-wrap gap-2 text-xs">
                <span aria-label={`刊登狀態：${publicationLabels[listing.status]}`} className={`rounded-full px-2.5 py-1 font-medium ${listing.status === "published" ? "bg-forest text-white" : "bg-stone-100 text-stone-600 dark:bg-white/10 dark:text-slate-300"}`}>{publicationLabels[listing.status]}</span>
                <span aria-label={`分析狀態：${analysisLabels[listing.analysis_status]}`} className={`rounded-full px-2.5 py-1 ${listing.analysis_status === "done" ? "bg-emerald-50 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200" : listing.analysis_status === "failed" ? "bg-red-50 text-red-700 dark:bg-red-950 dark:text-red-200" : "bg-amber-50 text-amber-800 dark:bg-amber-950 dark:text-amber-200"}`}>{analysisLabels[listing.analysis_status]}</span>
              </div>
              <div><h3 className="break-words text-lg font-semibold leading-snug">{listing.form.title}</h3><p className="mt-1 text-xs text-slate-500">{cityForDistrict(listing.form.district) === "台北市" ? "臺北市" : "新北市"} · {listing.form.district}</p></div>
              <p className="text-xl font-semibold tabular-nums text-forest dark:text-cream">{listing.form.rent.toLocaleString()} <span className="text-xs font-normal text-slate-500">元／月</span></p>
              <div className="mt-auto flex flex-wrap items-center gap-2 border-t border-forest/10 pt-3 dark:border-night-border">
                <button type="button" className="btn btn-ghost min-h-10 px-3 text-xs" disabled={busy || !config.enabled} onClick={() => edit(listing.house_id)}>編輯房源</button>
                <button type="button" className="btn min-h-10 bg-forest/5 px-3 text-xs text-forest hover:bg-forest/10 dark:bg-white/10 dark:text-cream" disabled={reviewSaving || !config.enabled} onClick={() => openReview(listing.house_id)}>確認設備{reviewStatuses[listing.house_id] === "confirmed" && <span aria-label="設備已確認"><FormIcon name="check" className="ml-1 h-4 w-4" /></span>}</button>
                <button type="button" className={`btn min-h-10 px-4 text-xs ${listing.status === "published" ? "btn-ghost" : "btn-primary"}`} disabled={busy || !config.enabled} onClick={() => setPublication(listing.house_id, listing.status !== "published")}>{listing.status === "published" ? "下架房源" : "發布房源"}</button>
                <button type="button" className="btn btn-ghost min-h-10 px-3 text-xs" disabled={listing.status !== "published"} onClick={() => void shareListing(listing)}>分享房源</button>
              </div>
            </div>
          </article>;
        })}</div>
      </section>}
      {reviewHouseId !== null && <LandlordDialog title="設備確認" onClose={closeReview} footer={<>
        <button type="button" className="btn btn-ghost min-h-11 px-6" disabled={reviewSaving} onClick={closeReview}>取消</button>
        <button type="button" className="btn btn-primary min-h-11 px-6" disabled={!review || reviewSaving || !config.enabled || reviewSnapshot !== review.snapshot} onClick={() => void saveReview()}>{reviewSaving ? "儲存中…" : "儲存確認結果"}</button>
      </>}>
        <p className="font-medium">{listings.find((item) => item.house_id === reviewHouseId)?.form.title ?? "正在讀取房源"}</p>
        {reviewLoading && <p role="status" className="text-sm text-slate-500">正在讀取設備資料…</p>}
        {reviewError && <p role="alert" className="rounded-xl bg-red-50 p-3 text-sm text-red-700 dark:bg-red-950 dark:text-red-200">{reviewError}</p>}
        <Toast message={reviewMessage} variant="brand" />
        {review && <>
          <LandlordEnvironmentAnalysis houseId={reviewHouseId} enabled={!!config.environment_enabled} equipmentStatus={review.analysis_status} />
          <div className="flex items-center gap-3 rounded-xl bg-forest/5 p-4 dark:bg-white/5"><img src="/home/cat-peek.webp" alt="" width={800} height={476} className="hidden h-16 w-24 shrink-0 object-contain sm:block" /><div className="min-w-0 space-y-1"><p role="status" className="text-sm font-medium">{review.analysis_status === "pending" ? (review.analysis_enabled ? "照片分析中，完成後會自動顯示結果；也可以先手動確認。" : "照片尚待分析，目前可先手動確認設備。") : review.analysis_status === "failed" ? "照片分析失敗，仍可手動確認設備。" : "照片分析完成，請核對下方設備。"}</p><p className="text-xs leading-5 text-slate-500">請以房源實際提供的設備為準。確認結果與原始照片辨識分開保存，儲存後不會自動發布。</p></div></div>
          {review.message && <p className="text-sm text-slate-500">{review.message}</p>}
          <div className="grid gap-3 sm:grid-cols-2">{[["房東原本填寫", review.listing_facilities], ["AI 照片辨識參考", review.detected_facilities]].map(([title, values]) => <div key={title as string} className="rounded-xl border border-forest/10 bg-white p-4 dark:border-night-border dark:bg-night-soft"><h3 className="mb-2 text-xs font-medium text-slate-500">{title}</h3><div className="flex flex-wrap gap-1.5">{(values as string[]).length ? (values as string[]).map((label) => <span key={label} className="rounded-full bg-forest/5 px-2.5 py-1 text-xs dark:bg-white/10">{label}</span>) : <span className="text-xs text-slate-400">尚無可用資訊</span>}</div></div>)}</div>
          {review.review_status === "confirmed" && <p className="text-sm text-forest dark:text-cream">目前設備已確認。</p>}
          {review.review_status === "stale" && <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-800 dark:bg-amber-950 dark:text-amber-200">照片、刊登設備或辨識結果已變更，需要重新確認；下方保留上次的選擇供參考。</p>}
          {reviewSnapshot !== review.snapshot && <p role="alert" className="text-sm text-amber-800 dark:text-amber-300">資料已更新。為保留你的修改，未自動更換選擇；請關閉視窗後再次點選「確認設備」再確認。</p>}
          <fieldset disabled={reviewSaving} className="space-y-3">
            <legend className="mb-2 font-semibold">最終設備清單</legend>
            <p className="text-xs leading-6 text-slate-500">取消錯誤設備，勾選正確或漏掉的設備，再儲存確認結果。</p>
            <BatchActions onSelect={() => { reviewDirty.current = true; setReviewMessage(""); setReviewFacilities([...review.options]); }} onClear={() => { reviewDirty.current = true; setReviewMessage(""); setReviewFacilities([]); }} />
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">{review.options.map((label) => <SelectionTile key={label} label={label} icon="equipment" checked={reviewFacilities.includes(label)} onChange={(checked) => {
              reviewDirty.current = true; setReviewMessage("");
              setReviewFacilities((current) => checked ? [...current, label] : current.filter((value) => value !== label));
            }} />)}</div>
          </fieldset>
          <section aria-label="照片辨識參考" className="space-y-3 border-t border-forest/10 pt-5 dark:border-night-border">
            <div><h3 className="font-semibold">照片與設備參考</h3><p className="mt-1 text-xs text-slate-500">點擊照片可放大查看；辨識結果僅供核對，可能有遺漏或誤判。</p></div>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{review.images.map((image, index) => <article key={image.sort_order} className="overflow-hidden rounded-xl border border-forest/10 bg-white dark:border-night-border dark:bg-night-soft">
              <button type="button" aria-label={`放大辨識照片 ${index + 1}`} className="block w-full bg-stone-100 p-2 dark:bg-black/20" onClick={() => setPhotoIndex(index)}><img src={image.url} alt={`辨識照片 ${index + 1}`} className="aspect-[4/3] w-full object-contain" /></button>
              <div className="space-y-2 p-3"><p className="text-xs text-slate-400">照片 {index + 1}</p><div className="flex flex-wrap gap-1.5">{image.status === "done" && image.detections.length ? [...new Set(image.detections.map((item) => item.label))].map((label) => <span key={label} className="rounded-full bg-emerald-50 px-2 py-1 text-xs text-forest dark:bg-emerald-950 dark:text-cream">{label}</span>) : <span className="text-xs text-slate-500">{image.status === "failed" ? "分析失敗，請手動核對" : image.status === "pending" ? "尚無分析結果" : "未辨識到設備，請手動核對"}</span>}</div></div>
            </article>)}</div>
          </section>
        </>}
      </LandlordDialog>}
      {photoIndex !== null && review?.images[photoIndex] && <LandlordDialog title="房源照片" onClose={() => setPhotoIndex(null)} footer={<>
        <button type="button" className="btn btn-ghost" disabled={photoIndex === 0} onClick={() => setPhotoIndex((index) => Math.max(0, index! - 1))}>上一張</button><span className="self-center text-sm text-slate-500">{photoIndex + 1} / {review.images.length}</span><button type="button" className="btn btn-ghost" disabled={photoIndex === review.images.length - 1} onClick={() => setPhotoIndex((index) => Math.min(review.images.length - 1, index! + 1))}>下一張</button>
      </>}><img src={review.images[photoIndex].url} alt={`房源大圖 ${photoIndex + 1}`} className="max-h-[65dvh] w-full object-contain" /></LandlordDialog>}
      {showForm && <form ref={formRef} noValidate onKeyDown={(event) => { if (event.key === "Enter" && !event.nativeEvent.isComposing && event.target instanceof HTMLInputElement) event.preventDefault(); }} onSubmit={submit} className="space-y-5" aria-label="房源刊登表單">
        <div className="flex flex-wrap items-center justify-between gap-4 px-1">
          <div><p className="mb-3 text-xs text-slate-500">房東專區 <span aria-hidden="true" className="mx-2">›</span>{editing ? "編輯房源" : "新增房源"}</p><h2 className="text-2xl font-semibold text-forest sm:text-3xl dark:text-cream">{editing ? "編輯房源" : "新增房源"}</h2><p className="mt-2 text-sm text-slate-500">填寫房源資訊，讓租客更了解你的房子。</p></div>
          <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => void leaveForm()}>我的房源</button>
        </div>
        <div className="grid items-start gap-5 lg:grid-cols-[11rem_minmax(0,1fr)] xl:grid-cols-[11rem_minmax(0,1fr)_14rem] 2xl:grid-cols-[12rem_minmax(0,1fr)_15rem]">
          <nav aria-label="刊登表單區塊" className="min-w-0 rounded-2xl border border-forest/10 bg-white p-4 shadow-sm lg:sticky lg:top-24 dark:border-night-border dark:bg-night-card">
            <div className="mb-3 flex items-center justify-between gap-3 text-sm font-semibold text-forest dark:text-cream"><span>刊登內容</span><span className="tabular-nums" aria-live="polite">{completedCount}/8</span></div>
            <div role="progressbar" aria-label="填寫進度" aria-valuemin={0} aria-valuemax={8} aria-valuenow={completedCount} className="mb-5 h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-white/10"><div className="h-full rounded-full bg-forest transition-[width] dark:bg-forest-soft" style={{ width: `${completedCount / 8 * 100}%` }} /></div>
            <div className="grid grid-cols-2 gap-1 sm:grid-cols-4 lg:grid-cols-1">{sections.map((section, index) => <a key={section.id} href={`#landlord-${section.id}`} aria-current={activeSection === section.id ? "location" : undefined} onClick={(event) => { event.preventDefault(); setActiveSection(section.id); document.getElementById(`landlord-${section.id}`)?.scrollIntoView?.({ behavior: "smooth", block: "start" }); }} className={`flex items-center gap-2 rounded-xl px-2 py-2.5 text-xs transition sm:text-sm ${activeSection === section.id ? "bg-emerald-50 font-semibold text-forest dark:bg-emerald-950 dark:text-cream" : "text-forest/80 hover:bg-forest/5 dark:text-cream dark:hover:bg-white/10"}`}>
              <span aria-hidden="true" className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs tabular-nums ${activeSection === section.id ? "bg-forest text-white" : "bg-stone-100 text-slate-500 dark:bg-white/10 dark:text-slate-300"}`}>{String(index + 1).padStart(2, "0")}</span>
              <span className="flex-1">{section.title}</span>{completed[section.id] && <><span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-forest text-white" aria-hidden="true"><FormIcon name="check" className="h-3 w-3" /></span><span className="sr-only">（已填寫）</span></>}
            </a>)}</div>
            <p className="mt-4 border-t border-forest/10 pt-3 text-xs leading-5 text-slate-400 dark:border-night-border">進度僅供參考，選填內容可略過。</p>
          </nav>
          <fieldset disabled={busy} className="min-w-0 space-y-5 sm:space-y-6">
            <FormSection id="basic">
              <fieldset>
                <legend className="mb-3 text-sm font-medium">{requiredMark}房型</legend>
                <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">{kinds.map((kind, index) => <label key={kind} className={`flex cursor-pointer flex-col items-center gap-3 rounded-xl border px-2 py-5 text-sm transition focus-within:ring-2 focus-within:ring-forest/40 ${form.kind === String(index + 1) ? "border-forest bg-emerald-50 text-forest dark:bg-emerald-950 dark:text-cream" : "border-slate-200 bg-white text-slate-500 hover:border-forest/40 dark:border-night-border dark:bg-night-soft dark:text-slate-300"}`}>
                  <input type="radio" className="sr-only" name="kind" aria-label={kind} value={index + 1} checked={form.kind === String(index + 1)} onChange={(e) => setForm({ ...form, kind: e.target.value })} />
                  <FormIcon name="home" className="h-7 w-7" /><span className="flex items-center gap-2 font-medium">{kind}{form.kind === String(index + 1) && <FormIcon name="check" className="h-4 w-4" />}</span>
                </label>)}</div>
              </fieldset>
              <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
                <label className="text-sm sm:col-span-2">{requiredMark}房源標題<input className={inputClass} required maxLength={100} aria-label="房源標題" {...fieldProps("title")} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />{fieldError("title")}</label>
                <label className="text-sm">{requiredMark}縣市<select aria-label="縣市" className={inputClass} required value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value as FormValues["city"], district: "" })}><option value="台北市">臺北市</option><option value="新北市">新北市</option></select></label>
                <label className="text-sm">{requiredMark}行政區<select aria-label="行政區" {...fieldProps("district")} required className={inputClass} value={form.district} onChange={(e) => setForm({ ...form, district: e.target.value })}><option value="">請選擇行政區</option>{cityDistricts[form.city].map((district) => <option key={district}>{district}</option>)}</select>{fieldError("district")}</label>
                <fieldset className="min-w-0 space-y-3 sm:col-span-2 xl:col-span-3">
                  <legend className="text-sm font-medium">詳細地址</legend>
                  {originalAddress !== null && <div className="rounded-xl bg-amber-50 p-3 text-xs leading-6 text-amber-900">原始地址：{originalAddress}。無法可靠拆分，已保留原文；請確認後儲存，或重新分欄填寫。</div>}
                  {rawAddress ? <><label className="block text-sm">{requiredMark}原始詳細地址<input aria-label="原始詳細地址" {...fieldProps("address")} className={inputClass} required maxLength={200} value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} /></label><button type="button" className="text-sm text-forest underline" onClick={() => setRawAddress(false)}>重新分欄填寫</button></> : <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
                    {addressFields.map(({ key, label, required }) => <div key={key} className={`min-w-0 text-sm ${key === "road" ? "col-span-2 sm:col-span-3" : ""}`}><label htmlFor={`address-${key}`}>{required && requiredMark}{label}</label><input id={`address-${key}`} aria-label={label} {...fieldProps(key === "floor" ? "address-floor" : key)} className={inputClass} required={required} maxLength={200} placeholder={key === "road" ? "例如民生東路" : key === "section" ? "例如五" : key === "number" ? "例如120之1" : undefined} value={addressParts[key]} onChange={(event) => { const next = { ...addressParts, [key]: event.target.value }; setAddressParts(next); setForm({ ...form, address: joinAddress(next) }); }} />{fieldError(key === "floor" ? "address-floor" : key)}</div>)}
                  </div>}
                  {fieldError("address")}<p className="text-xs text-slate-500">完整地址：{form.city === "台北市" ? "臺北市" : form.city}{form.district}{form.address || "（尚未填寫）"}</p>
                </fieldset>
                {numberFields.slice(0, 7).map(numericField)}
              </div>
              <div className="max-w-xs"><SelectionTile label="有電梯" icon="home" checked={form.has_elevator} onChange={(checked) => setForm({ ...form, has_elevator: checked })} /></div>
            </FormSection>
            <FormSection id="rent">
              <div className="grid gap-5 sm:grid-cols-2">{numberFields.slice(7).filter((field) => field.name !== "management_fee").map(numericField)}</div>
              <fieldset {...fieldProps("rent_includes")} tabIndex={-1}><legend className="mb-3 text-sm font-medium">{requiredMark}租金包含（可複選）</legend><div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <SelectionTile label="無" icon="rent" checked={form.rent_includes.includes("無")} onChange={(checked) => setForm({ ...form, rent_includes: checked ? ["無"] : [] })} />
                {rentIncludesOptions.map((item) => <SelectionTile key={item} label={item} icon="rent" checked={form.rent_includes.includes(item)} onChange={(checked) => toggleRentInclude(item, checked)} />)}
              </div>{fieldError("rent_includes")}</fieldset>
              <div className="grid gap-5 sm:grid-cols-2">
                {(["水費", "電費"] as const).map((fee) => {
                  const key = fee === "水費" ? "water_fee_method" : "electricity_fee_method";
                  return !form.rent_includes.includes(fee) && <label key={fee} className="block text-sm">{fee}計算方式<select aria-label={`${fee}計算方式`} className={inputClass} value={form[key] ?? ""} onChange={(e) => setForm({ ...form, [key]: e.target.value || null })}>
                    <option value="">請選擇（未提供）</option>
                    {[fee === "水費" ? "台水繳費" : "台電繳費", "平分帳單", "費用另計", "其他"].map((item) => <option key={item}>{item}</option>)}
                  </select></label>;
                })}
                {!form.rent_includes.includes("管理費") && <div className="space-y-3">
                  {numericField(numberFields.find((field) => field.name === "management_fee")!)}
                  <SelectionTile label="管理費：無" icon="rent" checked={form.management_fee === "0"} onChange={(checked) => setForm({ ...form, management_fee: checked ? "0" : "" })} />
                  <p className="text-xs text-slate-500">管理費金額為租金以外每月需另付的費用；無管理費請選「無」。</p>
                </div>}
              </div>
            </FormSection>
            <FormSection id="contact">
              <div className="grid gap-5 sm:grid-cols-2">
                <label className="text-sm">{requiredMark}聯絡人姓名／稱呼<input className={inputClass} required maxLength={100} autoComplete="name" aria-label="聯絡人姓名／稱呼" {...fieldProps("contact_name")} value={form.contact_name} onChange={(e) => setForm({ ...form, contact_name: e.target.value })} />{fieldError("contact_name")}</label>
                <label className="text-sm">{requiredMark}聯絡電話<input type="tel" className={inputClass} required minLength={8} maxLength={40} autoComplete="tel" placeholder="例如 0912-345-678 或 (02) 2345-6789" aria-label="聯絡電話" {...fieldProps("contact_phone")} value={form.contact_phone} onChange={(e) => setForm({ ...form, contact_phone: e.target.value })} />{fieldError("contact_phone")}</label>
                <label className="text-sm">聯絡身分<select className={inputClass} value={form.contact_role} onChange={(e) => setForm({ ...form, contact_role: e.target.value as FormValues["contact_role"] })}><option value="landlord">房東本人</option><option value="agent">代理人</option></select></label>
                <label className="text-sm">可聯絡時間（選填）<input className={inputClass} maxLength={200} placeholder="例如平日 18:00–21:00" value={form.contact_hours} onChange={(e) => setForm({ ...form, contact_hours: e.target.value })} /></label>
              </div>
              <label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1 accent-forest" checked={form.publish_contact} onChange={(e) => setForm({ ...form, publish_contact: e.target.checked })} />同意在已上架房源詳情公開以上聯絡資料</label>
            </FormSection>
            <FormSection id="equipment">
              <fieldset><legend className="mb-3 text-sm font-medium">設備</legend><BatchActions onSelect={() => batchFacilities(equipment, true)} onClear={() => batchFacilities(equipment, false)} /><div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-4">{facilityCheckboxes(equipment)}</div></fieldset>
              <fieldset><legend className="mb-3 text-sm font-medium">家具</legend><BatchActions onSelect={() => batchFacilities(furniture, true)} onClear={() => batchFacilities(furniture, false)} /><div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-4">{facilityCheckboxes(furniture)}</div></fieldset>
            </FormSection>
            <FormSection id="conditions">
              <BatchActions onSelect={() => setForm({ ...form, cooking_allowed: true, pet_allowed: true, rental_subsidy: true })} onClear={() => setForm({ ...form, cooking_allowed: false, pet_allowed: false, rental_subsidy: false })} />
              <div className="grid gap-3 sm:grid-cols-3">{([["cooking_allowed", "可開伙"], ["pet_allowed", "可養寵物"], ["rental_subsidy", "可申請租屋補助"]] as const).map(([key, label]) => <SelectionTile key={key} label={label} icon="check" checked={form[key]} onChange={(checked) => setForm({ ...form, [key]: checked })} />)}</div>
            </FormSection>
            <FormSection id="living">
              <div>
                <h4 className="text-sm font-semibold text-forest dark:text-cream">生活機能</h4>
                <p className="mb-3 mt-1 text-xs leading-5 text-slate-500">選取附近的生活設施，讓租客更了解周邊環境，可複選。</p>
                <BatchActions onSelect={() => setForm({ ...form, living_amenities: Object.keys(livingAmenities) })} onClear={() => setForm({ ...form, living_amenities: [] })} />
                <div className="grid grid-cols-2 gap-2 min-[360px]:grid-cols-3 sm:grid-cols-6 lg:grid-cols-3 xl:grid-cols-6">{livingGroups.map((group) => <fieldset key={group.title} className="contents">
                  <legend className="sr-only">{group.title}</legend>
                  {group.keys.map((key) => <SelectionTile key={key} label={livingAmenities[key]} icon={livingIcons[key]} stacked checked={form.living_amenities.includes(key)} onChange={(checked) => setForm({ ...form, living_amenities: checked ? [...form.living_amenities, key] : form.living_amenities.filter((item) => item !== key) })} />)}
                </fieldset>)}</div>
              </div>
              <fieldset className="min-w-0 border-t border-forest/10 pt-5 dark:border-night-border">
                <legend className="sr-only">附近交通</legend>
                <h4 className="text-sm font-semibold text-forest dark:text-cream">附近交通</h4>
                <p className="mb-3 mt-1 text-xs leading-5 text-slate-500">可填寫多個交通站點，最多 20 筆；由房東自填，未驗證站名或距離。</p>
                <div className="space-y-3">{form.nearby_transit.map((stop, index) => <div key={index} className="grid grid-cols-[minmax(0,1fr)_2.5rem] items-center gap-2 sm:grid-cols-[7rem_minmax(0,1fr)_2.5rem]">
                  <select aria-label={`交通類型 ${index + 1}`} className="input h-11 rounded-lg sm:col-start-1 sm:row-start-1" value={stop.type} onChange={(e) => setForm({ ...form, nearby_transit: form.nearby_transit.map((item, i) => i === index ? { ...item, type: e.target.value as NearbyTransit["type"] } : item) })}>{Object.entries(transitTypes).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select>
                  <input aria-label={`站名 ${index + 1}`} {...fieldProps(`station-${index}`)} className="input col-start-1 row-start-2 h-11 rounded-lg sm:col-start-2 sm:row-start-1" required maxLength={100} placeholder="輸入站名，例如大安站" value={stop.station_name} onChange={(e) => setForm({ ...form, nearby_transit: form.nearby_transit.map((item, i) => i === index ? { ...item, station_name: e.target.value } : item) })} />{fieldError(`station-${index}`)}
                  <button type="button" aria-label={`刪除交通站點 ${index + 1}`} className="col-start-2 row-span-2 row-start-1 flex h-11 w-10 items-center justify-center rounded-lg border border-slate-200 text-xl text-slate-500 transition hover:border-red-200 hover:bg-red-50 hover:text-red-600 sm:col-start-3 sm:row-span-1 dark:border-night-border" onClick={() => setForm({ ...form, nearby_transit: form.nearby_transit.filter((_, i) => i !== index) })}><span aria-hidden="true">−</span></button>
                </div>)}</div>
                <button type="button" className="btn btn-ghost mt-3 text-xs" disabled={form.nearby_transit.length >= 20} onClick={() => setForm({ ...form, nearby_transit: [...form.nearby_transit, { type: "mrt", station_name: "" }] })}><span aria-hidden="true">⊕</span> 新增交通站點</button>
              </fieldset>
              <label className="block text-sm">生活機能補充說明（選填）<textarea className={`${inputClass} h-auto min-h-24`} maxLength={2000} placeholder="例如：附近有超商與公園，採買、散步都方便。" value={form.living_notes} onChange={(e) => setForm({ ...form, living_notes: e.target.value })} /></label>
            </FormSection>
            <FormSection id="description">
              <label className="block text-sm">房源特色（選填）<textarea className={`${inputClass} h-auto min-h-36`} maxLength={10000} aria-label="房源特色" {...fieldProps("description")} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />{fieldError("description")}</label>
              <label className="block text-sm">其他補充說明<textarea className={`${inputClass} h-auto min-h-24`} maxLength={5000} value={form.additional_notes} onChange={(e) => setForm({ ...form, additional_notes: e.target.value })} /></label>
            </FormSection>
            <FormSection id="photos">
              {photoSafetyReviewing && <p role="status" className="rounded-xl bg-forest/5 p-3 text-sm text-forest dark:text-cream">照片上傳與安全審核中，請稍候…</p>}
              {photoSafetyMessage && <p role="alert" className="rounded-xl border border-red-100 bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200">{photoSafetyMessage}</p>}
              {config.nsfw_enabled && <p className="text-xs leading-6 text-slate-500">照片將進行色情與明顯裸露安全審核；可能出現誤判，未通過時請更換清楚、無裸露的房屋照片。任一張未通過時，本次照片均不會儲存。</p>}
              <p className="text-sm">{requiredMark}房源照片</p>
              <label className="flex cursor-pointer flex-col items-center gap-3 rounded-2xl border-2 border-dashed border-forest/20 bg-forest/[0.02] px-4 py-8 text-center transition hover:border-forest/50 hover:bg-forest/5 focus-within:ring-2 focus-within:ring-forest/40 dark:border-cream/20 dark:bg-white/5">
                <input {...fieldProps("photos")} aria-label="選擇房源照片" type="file" accept="image/jpeg,image/png,image/webp" multiple className="sr-only" onChange={(e) => { selectPhotos(e.target.files); e.target.value = ""; }} />
                <span className="rounded-full bg-forest/5 p-3 text-forest dark:bg-white/10 dark:text-cream"><FormIcon name="upload" className="h-6 w-6" /></span>
                <span className="font-medium text-forest dark:text-cream">點擊選擇照片</span>
                <span className="max-w-sm text-xs leading-6 text-slate-500 dark:text-slate-400">至少 1 張、最多 {config.max_images} 張；JPEG、PNG 或 WebP，每張最多 5 MB，本次上傳總計最多 30 MB。第一張是封面。</span>
              </label>
              {fieldError("photos")}
              {photos.length > 0 && <p className="text-xs text-slate-500">已選擇 {photos.length}／{config.max_images} 張照片</p>}
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-4">{photos.map((photo, index) => <div key={photo.id} className="overflow-hidden rounded-xl border border-forest/10 bg-white dark:border-night-border dark:bg-night-soft">
                <div className="relative"><img src={photo.url} alt={`房源照片 ${index + 1}`} className="aspect-[4/3] w-full object-cover" />{index === 0 && <span className="absolute left-2 top-2 rounded-full bg-forest px-2.5 py-1 text-xs text-white shadow-sm">封面</span>}</div>
                <div className="flex flex-wrap items-center justify-between gap-2 p-3 text-xs">{index === 0 ? <span className="text-forest/70 dark:text-cream/70">照片 {index + 1}</span> : <button type="button" className="rounded-md text-forest hover:underline dark:text-cream" aria-label={`設為封面照片 ${index + 1}`} onClick={() => setPhotos((current) => [photo, ...current.filter((item) => item.id !== photo.id)])}>設為封面</button>}<button type="button" className="rounded-md text-slate-500 hover:text-red-600" aria-label={`移除照片 ${index + 1}`} onClick={() => removePhoto(photo)}>移除</button></div>
              </div>)}</div>
            </FormSection>
            <div className="flex flex-col gap-4 rounded-2xl border border-forest/10 bg-white p-5 sm:flex-row sm:items-center sm:justify-between sm:p-6 dark:border-night-border dark:bg-night-card">
              <p className="max-w-md text-xs leading-6 text-slate-500">{editing ? "儲存變更不會改變刊登狀態；照片異動時會重新分析。" : "儲存後將建立房源並進行照片分析，完成後可至『我的房源』確認設備並發布。"}</p>
              <button type="submit" className="btn btn-primary min-h-11 w-full shrink-0 px-8 sm:w-auto" disabled={!config.enabled || busy}>{busy ? "儲存中…" : editing ? "儲存變更" : "儲存房源"}</button>
            </div>
          </fieldset>
          <aside aria-label="刊登提醒" className="min-w-0 space-y-5 lg:col-start-2 xl:sticky xl:top-24 xl:col-start-auto">
            <div className="rounded-2xl border border-emerald-100 bg-emerald-50/70 p-5 dark:border-night-border dark:bg-emerald-950/40">
              <h3 className="mb-4 flex items-center gap-2 text-lg font-semibold text-forest dark:text-cream"><FormIcon name="hint" className="h-6 w-6" />小提醒</h3>
              <ul className="list-disc space-y-3 pl-5 text-sm leading-6 text-slate-600 dark:text-slate-300">
                <li>請提供真實、完整的房源資訊。</li><li>照片越清楚，越能幫助租客了解空間。</li><li>附近交通與生活機能由你填寫，系統不會自動驗證。</li><li>新增房源預設為「未上架」，分析完成不會自動上架。</li>
              </ul>
            </div>
            <div className="rounded-2xl border border-forest/10 bg-white p-5 shadow-sm dark:border-night-border dark:bg-night-card">
              <img src="/home/cat-peek.webp" alt="" width={800} height={476} className="mx-auto mb-4 h-28 w-44 object-contain" />
              <h3 className="text-lg font-semibold text-forest dark:text-cream">準備好了嗎？</h3>
              <p className="mt-2 text-sm leading-7 text-slate-500">填寫完整資訊、選好封面照片，儲存後確認設備，再決定何時發布。</p>
              {!config.enabled && <p className="mt-3 text-xs leading-6 text-forest/70 dark:text-cream/70">目前僅供填寫與預覽，尚未開放儲存。</p>}
            </div>
          </aside>
        </div>
      </form>}
    </div>}
  </MemberPage>;
}

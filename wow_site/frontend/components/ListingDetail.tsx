"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import { FeatureState } from "@/components/FeatureState";
import {
  CompareButton,
  CompareLink,
  FavoriteButton,
  SourceLink,
} from "@/components/ListingActions";
import { ListingGallery, type GalleryImage } from "@/components/ListingGallery";
import { ListingNearby } from "@/components/ListingNearby";
import { RadarChart } from "@/components/RadarChart";
import { Toast, useToast } from "@/components/Toast";
import { api, getCachedUser } from "@/lib/api";
import { locateListingAddress } from "@/lib/google-maps";
import { toggleCompareId, useCompareIds } from "@/lib/compare";
import { loadSearchHref } from "@/lib/search-url";
import {
  buildDecision,
  formatAxisValue,
  formatDataDate,
  formatLayout,
} from "@/lib/listing-decision";
import {
  buildFeatureGroups,
  formatDistance,
  formatFloor,
  isFeatureVisible,
  perPingRent,
  type FeatureItem,
} from "@/lib/listing-display";
import type { Detail, Meta, RadarAxis } from "@/lib/types";

const AXIS_EXPLANATIONS: Record<string, string> = {
  rent: "月租金與同類相比的位置；越低越省。",
  area: "可使用坪數；越大越好。",
  rent_per_ping: "每坪租金；越低越好。",
  mrt: "最近捷運的直線距離；越近越好。",
  amenities: "591 刊登標示的設備數量；越多越好。",
};

// 對應收合時的 max-h-44（11rem）。
const DESCRIPTION_CLAMP_PX = 176;

function hasText(value: string | null | undefined): value is string {
  return Boolean(value?.trim());
}

function Section({
  id,
  title,
  description,
  actions,
  children,
}: {
  id: string;
  title: string;
  description?: string;
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section
      id={id}
      aria-labelledby={`${id}-heading`}
      className="card scroll-mt-24 p-5 sm:p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 id={`${id}-heading`} className="section-title flex items-center gap-3">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} className="h-7 w-7 shrink-0 text-forest dark:text-cream" aria-hidden="true">
              <path strokeLinecap="round" strokeLinejoin="round" d={
                id === "location" ? "M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3V6zm6-3v15m6-12v15" :
                id === "features" ? "M5 12V8a3 3 0 013-3h8a3 3 0 013 3v4M5 16H3v-4h18v4h-2M5 12v7m14-7v7M5 16h14" :
                id === "analysis" ? "M8 3h8v7a4 4 0 01-8 0V3zm0 2H4v3a4 4 0 004 4m8-7h4v3a4 4 0 01-4 4m-4 2v5m-4 2h8" :
                "M3 11l9-8 9 8M5 10v11h14V10M9 21v-7h6v7"
              } />
            </svg>
            {title}
          </h2>
          {description && (
            <p className="mt-1 text-[13px] leading-5 text-slate-500 dark:text-slate-400">
              {description}
            </p>
          )}
        </div>
        {actions}
      </div>
      <div className="mt-4">{children}</div>
    </section>
  );
}

function Fact({
  label,
  value,
  muted = false,
  highlight = false,
}: {
  label: string;
  value: ReactNode;
  muted?: boolean;
  highlight?: boolean;
}) {
  const valueClass = muted
    ? "text-sm font-medium text-slate-500 dark:text-slate-400"
    : highlight
      ? "text-base font-semibold text-emerald-700 dark:text-emerald-400"
      : "text-sm font-medium text-slate-900 dark:text-slate-100";
  return (
    <div>
      <dt className="text-xs font-medium text-slate-500 dark:text-slate-400">
        {label}
      </dt>
      <dd className={`mt-1 ${valueClass}`}>{value}</dd>
    </div>
  );
}

function AnalysisBlock({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <div className="detail-analysis-block rounded-xl bg-slate-50/70 p-4 dark:bg-white/5">
      <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} className="detail-analysis-icon" aria-hidden="true">
          <path strokeLinecap="round" strokeLinejoin="round" d={
            title === "租金位置" ? "M20 6c0 2-3.6 3-8 3S4 8 4 6s3.6-3 8-3 8 1 8 3zM4 6v12c0 2 3.6 3 8 3s8-1 8-3V6M4 12c0 2 3.6 3 8 3s8-1 8-3" :
            title === "主要優點" ? "M8 21H4V10h4m0 11h10a2 2 0 002-2l2-9H14V5a3 3 0 00-3-3l-3 8v11z" :
            title === "可能需要注意" ? "M12 8v5m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" :
            "M14 3H5v18h14V8l-5-5zm0 0v5h5M8 12h8m-8 4h8"
          } />
        </svg>
        {title}
      </h3>
      <div className="mt-2">{children}</div>
    </div>
  );
}

function Disclosure({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <details className="group rounded-xl border border-slate-200 dark:border-night-border">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-4 py-3 text-sm font-semibold text-slate-900 [&::-webkit-details-marker]:hidden dark:text-slate-100">
        <span>{title}</span>
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth={1.8}
          className="h-4 w-4 shrink-0 text-slate-400 transition group-open:rotate-180 dark:text-slate-500"
          aria-hidden="true"
        >
          <path d="m6 9 6 6 6-6" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </summary>
      <div className="border-t border-slate-200 px-4 py-4 text-sm leading-6 text-slate-700 dark:border-night-border dark:text-slate-300">
        {children}
      </div>
    </details>
  );
}

function BulletList({
  items,
  tone,
}: {
  items: string[];
  tone: "positive" | "caution" | "neutral";
}) {
  return (
    <ul className="space-y-1.5 text-sm leading-6 text-slate-700 dark:text-slate-300">
      {items.map((item) => (
        <li key={item} className="flex gap-2">
          <span
            aria-hidden="true"
            className={`mt-2 h-1.5 w-1.5 shrink-0 rounded-full ${
              tone === "positive"
                ? "bg-emerald-500"
                : tone === "caution"
                  ? "bg-amber-500"
                  : "bg-slate-400 dark:bg-slate-500"
            }`}
          />
          <span>{item}</span>
        </li>
      ))}
    </ul>
  );
}

function StatusIcon({ status }: { status: FeatureItem["status"] }) {
  if (status === "listed") {
    return (
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth={1.8}
        className="h-4 w-4 shrink-0 text-emerald-700 dark:text-emerald-400"
        aria-hidden="true"
      >
        <circle cx="12" cy="12" r="9" />
        <path d="m8.5 12 2.5 2.5 4.5-5" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    );
  }
  if (status === "detected") {
    return (
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth={1.8}
        className="h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400"
        aria-hidden="true"
      >
        <path d="M4 7h3l2-2h6l2 2h3v12H4V7Z" />
        <circle cx="12" cy="13" r="3.5" />
      </svg>
    );
  }
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      className="h-4 w-4 shrink-0 text-slate-400 dark:text-slate-500"
      aria-hidden="true"
    >
      <circle cx="12" cy="12" r="9" />
      <path d="M9.5 9a2.5 2.5 0 1 1 4 2c-.9.7-1.5 1.2-1.5 2.5" strokeLinecap="round" />
      <path d="M12 17h.01" strokeLinecap="round" />
    </svg>
  );
}

function TransitIcon({ kind }: { kind: "mrt" | "bus" }) {
  const className = "h-4 w-4 shrink-0 text-slate-400 dark:text-slate-500";
  if (kind === "mrt") {
    return (
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth={1.8}
        className={className}
        aria-hidden="true"
      >
        <rect x="5" y="3" width="14" height="15" rx="3" />
        <path d="M5 11h14M8 21l2-3M16 21l-2-3" strokeLinecap="round" />
        <circle cx="9" cy="15" r=".5" />
        <circle cx="15" cy="15" r=".5" />
      </svg>
    );
  }
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      className={className}
      aria-hidden="true"
    >
      <rect x="4" y="3" width="16" height="15" rx="2" />
      <path d="M4 11h16M7 21v-3M17 21v-3" strokeLinecap="round" />
      <circle cx="8" cy="15" r=".5" />
      <circle cx="16" cy="15" r=".5" />
    </svg>
  );
}

function TransitCard({
  kind,
  label,
  name,
  distance,
}: {
  kind: "mrt" | "bus";
  label: string;
  name: string | null;
  distance: number | null;
}) {
  return (
    <div className="rounded-xl bg-slate-50/70 p-4 dark:bg-white/5">
      <div className="flex items-center gap-2 text-xs font-medium text-slate-500 dark:text-slate-400">
        <TransitIcon kind={kind} />
        {label}
      </div>
      <p className="mt-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
        {name ?? "尚未提供"}
      </p>
      <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
        {distance === null ? (
          "尚未提供距離"
        ) : (
          <>
            {formatDistance(distance)}{" "}
            <span className="text-xs text-slate-500 dark:text-slate-400">
              直線距離
            </span>
          </>
        )}
      </p>
    </div>
  );
}

function FeatureRow({
  item,
  evidenceFresh,
  galleryPositions,
  onOpenPhoto,
}: {
  item: FeatureItem;
  evidenceFresh: boolean;
  galleryPositions: Set<number>;
  onOpenPhoto: (position: number, name: string) => void;
}) {
  const position = item.evidence.find((entry) =>
    galleryPositions.has(entry.position)
  )?.position;
  const canOpen =
    item.source === "photo" &&
    item.status === "detected" &&
    evidenceFresh &&
    position !== undefined;
  const content = (
    <>
      <span className="flex min-w-0 items-center gap-2">
        <StatusIcon status={item.status} />
        <span className="truncate text-sm font-medium text-slate-900 dark:text-slate-100">
          {item.name}
        </span>
      </span>
      {item.source === "listing" ? (
        <span
          className="inline-flex items-center text-[11px] font-medium text-emerald-700 dark:text-emerald-400"
          title={item.listingLabel ? `來源：${item.listingLabel}` : "來源：591 刊登設備欄位"}
        >
          {item.listingLabel ?? "591"}{!item.listingLabel && <span className="sr-only"> 刊登標示</span>}
        </span>
      ) : (
        <span
          className="inline-flex items-center text-[11px] font-medium text-amber-700 dark:text-amber-300"
          title="來源：AI 照片標記，並非 100% 正確"
        >
          照片<span className="sr-only">，AI 標記並非 100% 正確</span>
        </span>
      )}
    </>
  );
  const shell =
    "flex w-full flex-wrap items-center justify-between gap-1.5 rounded-xl bg-slate-50/70 px-3 py-2.5 text-left dark:bg-white/5";

  if (!canOpen) {
    return <li className={shell}>{content}</li>;
  }

  return (
    <li>
      <button
        type="button"
        className={`${shell} transition hover:bg-slate-100 focus-visible:ring-2 focus-visible:ring-emerald-600 dark:hover:bg-white/10`}
        title="點擊查看辨識照片"
        onClick={() => onOpenPhoto(position, item.name)}
      >
        {content}
      </button>
    </li>
  );
}

function FeatureGrid({
  items,
  evidenceFresh,
  galleryPositions,
  onOpenPhoto,
}: {
  items: FeatureItem[];
  evidenceFresh: boolean;
  galleryPositions: Set<number>;
  onOpenPhoto: (position: number, name: string) => void;
}) {
  return (
    <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3">
      {items.map((item) => (
        <FeatureRow
          key={item.key}
          item={item}
          evidenceFresh={evidenceFresh}
          galleryPositions={galleryPositions}
          onOpenPhoto={onOpenPhoto}
        />
      ))}
    </ul>
  );
}

function RadarAxisRow({ axis, isLandlord = false }: { axis: RadarAxis; isLandlord?: boolean }) {
  return (
    <div className="rounded-xl bg-slate-50/70 p-3 dark:bg-white/5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <span className="text-sm font-medium text-slate-900 dark:text-slate-100">
          {axis.label}
        </span>
        <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">
          {formatAxisValue(axis)}
        </span>
      </div>
      <p className="mt-1 text-[13px] leading-5 text-slate-500 dark:text-slate-400">
        {isLandlord && axis.key === "amenities" ? "房東提供的設備數量；越多越好。" : AXIS_EXPLANATIONS[axis.key] ?? ""}
      </p>
      {axis.score !== null ? (
        <>
          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-200 dark:bg-white/10">
            <div
              className="h-full rounded-full bg-emerald-600 dark:bg-emerald-500"
              style={{ width: `${axis.score}%` }}
            />
          </div>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            優於 {axis.score}% 同類
          </p>
        </>
      ) : (
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
          資料不足，未列入比較
        </p>
      )}
    </div>
  );
}

export function ListingDetail({
  id,
  onBack,
}: {
  id: string;
  onBack?: () => void;
}) {
  const [detail, setDetail] = useState<Detail | null>(null);
  const [locatedAddress, setLocatedAddress] = useState<{
    id: number; address: string; latitude: number; longitude: number; approximate: boolean;
  } | null>(null);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");
  const [searchHref, setSearchHref] = useState("/search");
  const [previewIndex, setPreviewIndex] = useState<number | null>(null);
  const [previewNote, setPreviewNote] = useState<string | null>(null);
  const [descriptionExpanded, setDescriptionExpanded] = useState(false);
  const [descriptionOverflows, setDescriptionOverflows] = useState(false);
  const { toast, showToast } = useToast();
  const compareIds = useCompareIds();
  const previewRef = useRef<HTMLDialogElement>(null);
  const descriptionRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const dialog = previewRef.current;
    if (!dialog) return;
    if (previewIndex === null) {
      if (dialog.open) dialog.close();
      return;
    }
    if (!dialog.open) dialog.showModal();
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previousOverflow;
    };
  }, [previewIndex]);

  useEffect(() => {
    setSearchHref(loadSearchHref());
    setDetail(null);
    setSaved(false);
    setError("");
    setPreviewIndex(null);
    setPreviewNote(null);
    setDescriptionExpanded(false);
    api<Detail>(`/api/listings/${id}`).then(setDetail).catch((e) => setError(e.message));
    api<Meta>("/api/meta").then(setMeta).catch(() => undefined);
    if (getCachedUser()) {
      api<{ items: { id: number }[] }>("/api/favorites")
        .then((data) => setSaved(data.items.some((item) => item.id === Number(id))))
        .catch(() => undefined);
    }
  }, [id]);

  useEffect(() => {
    if (!detail || detail.source !== "landlord" || !detail.full_address ||
      (Number.isFinite(detail.latitude) && Number.isFinite(detail.longitude))) return;
    let cancelled = false;
    locateListingAddress(detail.full_address).then((point) => {
      if (!cancelled && point) setLocatedAddress({ ...point, id: detail.id, address: detail.full_address! });
    });
    return () => { cancelled = true; };
  }, [detail?.id, detail?.source, detail?.full_address, detail?.latitude, detail?.longitude]);

  useEffect(() => {
    if (!detail) return;
    const media = window.matchMedia("(max-width: 767px)");
    const sync = () => {
      document.body.style.paddingBottom = media.matches ? "6.5rem" : "";
    };
    sync();
    media.addEventListener("change", sync);
    return () => {
      media.removeEventListener("change", sync);
      document.body.style.paddingBottom = "";
    };
  }, [detail]);

  useEffect(() => {
    const element = descriptionRef.current;
    if (!detail?.description || !element) {
      setDescriptionOverflows(false);
      return;
    }
    const measure = () =>
      setDescriptionOverflows(
        element.scrollHeight > DESCRIPTION_CLAMP_PX + 8
      );
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, [detail?.description]);

  async function toggleFavorite() {
    if (!detail) return;
    if (!getCachedUser()) {
      showToast("請先登入才能收藏");
      return;
    }
    if (detail.delisted && !saved) {
      showToast("已下架的刊登無法加入收藏");
      return;
    }
    try {
      await api(`/api/favorites/${id}`, { method: saved ? "DELETE" : "PUT" });
      setSaved(!saved);
      showToast(saved ? "已從收藏移除" : "已加入收藏");
    } catch (e) {
      showToast((e as Error).message);
    }
  }

  if (error && !detail)
    return (
      <div className="space-y-4">
        <p
          role="alert"
          className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700 ring-1 ring-rose-200 dark:bg-rose-500/10 dark:text-rose-300 dark:ring-rose-500/30"
        >
          {error}
        </p>
        {onBack ? (
          <button type="button" className="btn btn-ghost" onClick={onBack}>
            返回搜尋
          </button>
        ) : (
          <Link href={searchHref} className="btn btn-ghost">
            返回搜尋
          </Link>
        )}
      </div>
    );

  if (!detail)
    return (
      <div className="space-y-6">
        <div className="card h-48 animate-pulse bg-slate-100 dark:bg-white/10" />
        <div className="card h-[440px] animate-pulse bg-slate-100 dark:bg-white/10" />
        <div className="grid gap-6">
          <div className="card h-64 animate-pulse bg-slate-100 dark:bg-white/10" />
          <div className="card h-64 animate-pulse bg-slate-100 dark:bg-white/10" />
        </div>
      </div>
    );

  const decision = buildDecision(detail);
  const inCompare = compareIds.includes(detail.id);
  const gallery: GalleryImage[] = detail.images.flatMap((picture) =>
    picture.url
      ? [
          {
            position: picture.position,
            url: picture.url,
            alt: `${detail.title ?? "房屋"}照片 ${picture.position}`,
          },
        ]
      : []
  );
  const imageCount = gallery.length;
  const layout = formatLayout(detail);
  const areaPing =
    detail.area_ping !== null && detail.area_ping > 0 ? detail.area_ping : null;
  const area = areaPing !== null ? `${areaPing} 坪` : "尚未提供";
  const rent =
    Number.isFinite(detail.rent) && detail.rent > 0 ? detail.rent : null;
  const radarPerPing =
    detail.radar?.axes.find((axis) => axis.key === "rent_per_ping")?.value ?? null;
  const perPing =
    radarPerPing !== null && radarPerPing > 0
      ? Math.round(radarPerPing)
      : perPingRent(rent, areaPing);
  const floor = formatFloor(detail.floor, detail.total_floor);
  const isLandlord = detail.source === "landlord";
  const dataDate = formatDataDate(detail.upload_date);
  const depositText = hasText(detail.deposit) ? detail.deposit : null;
  const managementFeeText = hasText(detail.management_fee)
    ? detail.management_fee
    : null;
  const waterFeeText = hasText(detail.water_fee) ? detail.water_fee : null;
  const electricityFeeText = hasText(detail.electricity_fee)
    ? detail.electricity_fee
    : null;
  const rentIncludesText = hasText(detail.rent_includes)
    ? detail.rent_includes
    : null;
  const serviceFeeText = hasText(detail.service_fee) ? detail.service_fee : null;
  const parkingFeeText = hasText(detail.parking_fee) ? detail.parking_fee : null;
  const rentalPeriodText = hasText(detail.rental_period)
    ? detail.rental_period
    : null;

  const located = isLandlord && locatedAddress?.id === detail.id && locatedAddress.address === detail.full_address
    ? locatedAddress : null;
  const storedCoords = typeof detail.latitude === "number" && Number.isFinite(detail.latitude)
    && typeof detail.longitude === "number" && Number.isFinite(detail.longitude);
  const latitude = storedCoords
      ? detail.latitude
      : located?.latitude ?? null;
  const longitude = storedCoords
      ? detail.longitude
      : located?.longitude ?? null;
  const hasCoords = latitude !== null && longitude !== null;
  const approximateLocation = detail.approximate === true || located?.approximate === true || !hasCoords;
  const mapQuery = hasCoords
    ? `${latitude},${longitude}`
    : detail.full_address;
  const mapsLink = mapQuery
    ? `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(mapQuery)}`
    : null;

  const radar = detail.radar;
  const radarAxes = radar?.axes.filter((axis) => axis.score !== null) ?? [];
  const radarMissing =
    radar?.axes.filter((axis) => axis.score === null).map((axis) => axis.label) ??
    [];
  const rentTone =
    decision.rent.level === "low"
      ? "bg-emerald-50 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300"
      : decision.rent.level === "high"
        ? "bg-amber-50 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300"
        : decision.rent.level === "fair"
          ? "bg-slate-100 text-slate-700 dark:bg-white/10 dark:text-slate-200"
          : "bg-slate-100 text-slate-500 dark:bg-white/10 dark:text-slate-400";
  const credibilityTone =
    decision.credibility.level === "high"
      ? "bg-emerald-50 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300"
      : decision.credibility.level === "low"
        ? "bg-rose-50 text-rose-700 dark:bg-rose-500/10 dark:text-rose-300"
        : "bg-amber-50 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300";

  const missingRules = ["可開伙", "可養寵物"].filter(
    (name) => !detail.amenities.includes(name)
  );
  const featureGroups = buildFeatureGroups(detail, meta);
  const rulesGroup = featureGroups.find((group) => group.key === "rules");
  const rulesItems =
    rulesGroup?.items.filter((item) => item.status === "listed") ?? [];
  const features =
    featureGroups.find((group) => group.key === "features")?.items ?? [];
  const visibleFeatures = features.filter(isFeatureVisible);
  const detectedPhotos = featureGroups.flatMap((group) =>
    group.items.filter(
      (item) => item.source === "photo" && item.status === "detected"
    )
  );
  const galleryPositions = new Set(gallery.map((image) => image.position));
  const evidenceFresh = detail.inference
    ? detail.inference.image_count === detail.images.length
    : true;

  const pending: string[] = [];
  if (!detail.radar) pending.push("同類租金比較尚未建立");
  const missingCore: string[] = [];
  if (!depositText) missingCore.push("押金");
  if (!rentalPeriodText) missingCore.push("租期");
  const managementIncluded =
    hasText(rentIncludesText) &&
    rentIncludesText.includes("管理費") &&
    !rentIncludesText.includes("不含管理費") &&
    !rentIncludesText.includes("未含管理費");
  if (!managementFeeText && !managementIncluded) missingCore.push("管理費");
  if (missingCore.length > 0) {
    pending.push(`${missingCore.join("、")}（${isLandlord ? "房東" : "591"} 未提供）`);
  }
  if (missingRules.length > 0) {
    pending.push(`${missingRules.join("、")}（${isLandlord ? "房東未提供" : "591 未標示"}，不代表禁止）`);
  }
  if (!isLandlord && !detail.inferred && imageCount > 0) {
    pending.push("照片辨識尚未完成");
  }
  if (approximateLocation && mapQuery) {
    pending.push("位置為地址地理編碼的概略位置");
  }

  const preview = previewIndex === null ? null : gallery[previewIndex];

  function openPreview(index: number, note: string | null = null) {
    setPreviewNote(note);
    setPreviewIndex(index);
  }

  function stepPreview(delta: number) {
    if (gallery.length < 2) return;
    setPreviewNote(null);
    setPreviewIndex((current) => {
      if (current === null) return current;
      return Math.min(Math.max(current + delta, 0), gallery.length - 1);
    });
  }

  function openEvidence(position: number, name: string) {
    const index = gallery.findIndex((image) => image.position === position);
    if (index < 0) return;
    openPreview(index, `AI 照片標記：${name}（並非 100% 正確）`);
  }

  function toggleCompare() {
    if (!detail) return;
    const before = compareIds;
    const ids = toggleCompareId(detail.id);
    const added = ids.includes(detail.id) && !before.includes(detail.id);
    if (added && before.length >= 4) {
      showToast("已加入比較（最多 4 間，已移除最久加入的一間）");
    } else {
      showToast(ids.includes(detail.id) ? "已加入比較" : "已從比較移除");
    }
  }

  return (
    <article className="listing-detail space-y-4">
      <section className="detail-hero home-hero relative isolate overflow-hidden rounded-3xl px-5 py-10 sm:py-12" aria-label="WOW 挖屋陪你找好窩">
        <div className="relative z-10 mx-auto max-w-lg text-center">
          <p className="mb-2 text-xs font-semibold tracking-[0.2em] text-forest/70 dark:text-cream/70">把喜歡的房子，慢慢看成家的樣子。</p>
          <h2 className="font-display text-3xl font-black tracking-tight text-forest sm:text-5xl dark:text-cream">挖到你的理想好窩</h2>
        </div>
      </section>
      <div className="flex flex-wrap items-center justify-between gap-2">
        {onBack ? (
          <button
            type="button"
            onClick={onBack}
            className="inline-flex items-center gap-1.5 text-sm text-slate-500 transition hover:text-emerald-700 dark:text-slate-400 dark:hover:text-emerald-400"
          >
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={1.8}
              className="h-4 w-4"
              aria-hidden="true"
            >
              <path d="m15 18-6-6 6-6" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            返回搜尋結果
          </button>
        ) : (
          <Link
            href={searchHref}
            className="inline-flex items-center gap-1.5 text-sm text-slate-500 transition hover:text-emerald-700 dark:text-slate-400 dark:hover:text-emerald-400"
          >
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={1.8}
              className="h-4 w-4"
              aria-hidden="true"
            >
              <path d="m15 18-6-6 6-6" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            返回搜尋結果
          </Link>
        )}
        {detail.delisted && (
          <span className="badge bg-amber-50 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300">
            已下架
          </span>
        )}
      </div>

      {detail.delisted && (
        <p
          role="status"
          className="rounded-xl bg-amber-50 px-4 py-3 text-sm font-medium text-amber-800 ring-1 ring-amber-200 dark:bg-amber-500/10 dark:text-amber-200 dark:ring-amber-500/30"
        >
          {isLandlord ? "此房源已下架，資訊僅供參考，請勿再聯絡。" : "此刊登已從 591 下架，資訊僅供參考，請勿再聯絡。"}
        </p>
      )}

      <header className="detail-overview card overflow-hidden">
        <div className="detail-overview-content p-5 sm:p-6">
          <div className="detail-overview-top flex flex-wrap items-start justify-between gap-5">
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                {detail.district && (
                  <span className="badge bg-emerald-50 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300">
                    {detail.district}
                  </span>
                )}
                {detail.rental_type && (
                  <span className="badge bg-slate-100 text-slate-600 dark:bg-white/10 dark:text-slate-300">
                    {detail.rental_type}
                  </span>
                )}
                {detail.renovation && (
                  <span
                    className="badge bg-slate-100 text-slate-600 dark:bg-white/10 dark:text-slate-300"
                    title="依刊登照片推估，僅供參考"
                  >
                    {detail.renovation.label}（照片推估）
                  </span>
                )}
                {detail.upload_date && (
                  <span className="badge bg-slate-100 text-slate-600 dark:bg-white/10 dark:text-slate-300">
                    資料日期 {dataDate}
                  </span>
                )}
              </div>
              <h1 className="mt-3 break-words text-2xl font-bold leading-tight tracking-tight text-slate-900 sm:text-[28px] dark:text-slate-100">
                {detail.title ?? "尚未提供房屋標題"}
              </h1>
              <p className="mt-2 hidden break-words text-sm leading-6 text-slate-500 sm:block dark:text-slate-400">
                {detail.full_address ?? "尚未提供地址"}
              </p>
            </div>
            <div className="w-full shrink-0 sm:w-auto sm:text-right">
              <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
                月租金
              </p>
              <p className="mt-1 text-3xl font-bold tracking-tight text-forest dark:text-emerald-400">
                {rent !== null && <span className="mr-1 text-xl">NT$</span>}
                {rent === null ? "尚未提供" : rent.toLocaleString()}
                {rent !== null && (
                  <span className="ml-1 text-sm font-medium text-slate-500 dark:text-slate-400">
                    /月
                  </span>
                )}
              </p>
              <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
                {perPing !== null
                  ? `約 ${perPing.toLocaleString()} 元/坪`
                  : "每坪租金尚未提供"}
              </p>
            </div>
          </div>
          <dl className="detail-overview-facts hidden flex-wrap gap-x-5 gap-y-2 sm:flex">
            <Fact label="坪數" value={area} />
            <Fact label="樓層" value={floor} />
            {detail.kind === 1 && <Fact label="格局" value={layout} />}
            <Fact label="類型" value={detail.rental_type ?? "尚未提供"} />
            {rentalPeriodText && <Fact label="租期" value={rentalPeriodText} />}
          </dl>
          <div className="detail-overview-actions hidden flex-wrap items-center justify-end gap-3 md:flex">
            <FavoriteButton
              saved={saved}
              disabled={detail.delisted && !saved}
              onClick={toggleFavorite}
            />
            <CompareButton
              inCompare={inCompare}
              disabled={detail.delisted && !inCompare}
              onClick={toggleCompare}
            />
            <CompareLink count={compareIds.length} />
          </div>
        </div>
        {error && (
          <p role="alert" className="px-5 py-2 text-sm text-rose-600 dark:text-rose-400">
            {error}
          </p>
        )}
      </header>

      {gallery.length > 0 ? (
        <ListingGallery images={gallery} onOpen={openPreview} />
      ) : (
        <Section id="photos" title="房屋照片">
          <p className="rounded-xl bg-slate-50/70 px-4 py-3 text-sm text-slate-600 dark:bg-white/5 dark:text-slate-300">
            這間房屋沒有照片。
          </p>
        </Section>
      )}

      <div className="grid gap-6">
        <div className="detail-sections min-w-0">
          <Section
            id="analysis"
            title="WOW 挖屋分析"
            description={isLandlord ? "依房東填寫資料整理，僅供參考。" : "依 591 刊登資料與同類百分位整理，僅供參考，不是租賃建議。"}
            actions={
              <a
                href="#comparison"
                className="text-sm font-medium text-emerald-700 underline-offset-4 hover:underline dark:text-emerald-400"
              >
                查看評分依據 ↓
              </a>
            }
          >
            <div className="grid items-start gap-3 sm:grid-cols-2">
              <AnalysisBlock title="租金位置">
                <span className={`badge ${rentTone}`}>{decision.rent.label}</span>
                <p className="mt-2 text-sm leading-6 text-slate-700 dark:text-slate-300">
                  {decision.rent.detail}
                </p>
                <p className="mt-1 text-[13px] leading-5 text-slate-500 dark:text-slate-400">
                  {decision.rent.note}
                </p>
              </AnalysisBlock>
              <AnalysisBlock title="主要優點">
                {decision.strengths.length > 0 ? (
                  <BulletList items={decision.strengths} tone="positive" />
                ) : (
                  <p className="text-sm leading-6 text-slate-600 dark:text-slate-300">
                    租金以外的條件與同類相近，沒有明顯優勢。
                  </p>
                )}
              </AnalysisBlock>
              <AnalysisBlock title="可能需要注意">
                {decision.cautions.length > 0 ? (
                  <BulletList items={decision.cautions} tone="caution" />
                ) : (
                  <p className="text-sm leading-6 text-slate-600 dark:text-slate-300">
                    未發現明顯資料缺口或弱項。
                  </p>
                )}
              </AnalysisBlock>
              <AnalysisBlock title="尚未確認的重要資訊">
                {pending.length > 0 ? (
                  <BulletList items={pending} tone="caution" />
                ) : (
                  <p className="text-sm leading-6 text-slate-600 dark:text-slate-300">
                    目前沒有其他重大未確認事項。
                  </p>
                )}
                <details className="group mt-2 text-[13px] leading-5 text-slate-500 dark:text-slate-400">
                  <summary className="flex cursor-pointer list-none items-center gap-1 font-medium text-slate-600 [&::-webkit-details-marker]:hidden dark:text-slate-300">
                    資料可信度：
                    <span className={`badge ${credibilityTone}`}>{decision.credibility.label}</span>
                    <span className="sr-only">查看可信度依據</span>
                    <svg
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth={1.8}
                      className="h-3.5 w-3.5 shrink-0 transition group-open:rotate-180"
                      aria-hidden="true"
                    >
                      <path
                        d="m6 9 6 6 6-6"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      />
                    </svg>
                  </summary>
                  <ul className="mt-1.5 list-disc space-y-1 pl-5">
                    {decision.credibility.reasons.map((reason) => (
                      <li key={reason}>{reason}</li>
                    ))}
                  </ul>
                </details>
              </AnalysisBlock>
            </div>
          </Section>

          <Section
            id="conditions"
            title="租金與基本條件"
            description={isLandlord ? "房東自行填寫；未提供的欄位不推估。" : "591 固定快照；未提供的欄位不推估。"}
          >
            <dl className="grid grid-cols-2 gap-x-6 gap-y-4">
              <Fact
                label="每月租金"
                value={rent === null ? "尚未提供" : `${rent.toLocaleString()} 元`}
                highlight
              />
              <Fact
                label="每坪租金"
                value={
                  perPing === null
                    ? "尚未提供"
                    : `約 ${perPing.toLocaleString()} 元`
                }
              />
              <Fact label="坪數" value={area} />
              <Fact
                label="房屋類型"
                value={detail.rental_type ?? "尚未提供"}
              />
              <Fact label="樓層" value={floor} />
              {detail.kind === 1 && <Fact label="格局" value={layout} />}
              <Fact
                label="押金"
                value={depositText ?? "尚未提供"}
                muted={!depositText}
              />
              <Fact
                label="租期"
                value={rentalPeriodText ?? "尚未提供"}
                muted={!rentalPeriodText}
              />
              {managementFeeText && (
                <Fact label="管理費" value={managementFeeText} />
              )}
              {waterFeeText && <Fact label="水費" value={waterFeeText} />}
              {electricityFeeText && (
                <Fact label="電費" value={electricityFeeText} />
              )}
              {rentIncludesText && (
                <Fact label="租金含" value={rentIncludesText} />
              )}
              {serviceFeeText && <Fact label="服務費" value={serviceFeeText} />}
              {parkingFeeText && (
                <Fact label="車位租金" value={parkingFeeText} />
              )}
            </dl>
            <details className="mt-4 rounded-xl border border-forest/10 p-3 dark:border-white/10">
              <summary className="cursor-pointer text-sm font-medium text-forest dark:text-cream">查看租金比較與樣本數</summary>
            <div className="mt-3 rounded-xl bg-slate-50/70 p-4 dark:bg-white/5">
              <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                租金與同類比較
              </p>
              <p className="mt-1 text-sm leading-6 text-slate-700 dark:text-slate-300">
                {decision.rent.detail}
              </p>
              <p className="mt-1 text-[13px] leading-5 text-slate-500 dark:text-slate-400">
                {decision.rent.note}
              </p>
              <div className="mt-3">
                <Disclosure title="比較條件與樣本數">
                  {radar ? (
                    <div className="space-y-2">
                      <p>比較範圍：{radar.cohort.label}</p>
                      <p>
                        樣本數：{radar.cohort.sample_size.toLocaleString()} 間
                        {radar.cohort.fallback ? "（已放寬比較範圍）" : ""}
                      </p>
                      <p>
                        租金以月租百分位表示；每坪租金為月租除以坪數。本站未提供同類租金中位數，因此不顯示差額。
                      </p>
                    </div>
                  ) : (
                    <p>目前沒有同類比較資料，無法列出比較條件。</p>
                  )}
                </Disclosure>
              </div>
            </div>
            <p className="mt-3 text-[13px] leading-5 text-slate-500 dark:text-slate-400">
              押金與租期為{isLandlord ? "房東填寫" : " 591 刊登標示"}，未提供時顯示「尚未提供」；其他費用欄位未顯示代表刊登未標示。本站不推估固定每月總成本。
            </p>
            </details>
          </Section>

          <Section
            id="location"
            title="地點與交通"
            description="地址為地理編碼結果，位置僅供參考。"
            actions={
              mapsLink ? (
                <a
                  href={mapsLink}
                  target="_blank"
                  rel="noreferrer"
                  className="btn btn-ghost px-3 py-1.5 text-xs"
                >
                  在 Google 地圖開啟 ↗
                </a>
              ) : undefined
            }
          >
            <div className="overflow-hidden rounded-xl border border-slate-200 dark:border-night-border">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3 dark:border-night-border">
                <p className="min-w-0 break-words text-sm font-medium text-slate-900 dark:text-slate-100">
                  {detail.full_address ?? "尚未提供地址"}
                </p>
                {approximateLocation && mapQuery && (
                  <span className="badge bg-slate-100 text-slate-600 dark:bg-white/10 dark:text-slate-300">
                    概略位置
                  </span>
                )}
              </div>
              {latitude !== null && longitude !== null ? (
                <div className="border-t border-slate-200 p-3 sm:p-4 dark:border-night-border">
                  <ListingNearby
                    key={detail.id}
                    listingId={detail.id}
                    latitude={latitude}
                    longitude={longitude}
                    approximate={approximateLocation}
                  />
                </div>
              ) : (
                <div className="flex h-40 items-center justify-center bg-slate-50 px-4 text-center text-sm text-slate-600 dark:bg-white/5 dark:text-slate-300">
                  {mapsLink ? (
                    <a
                      href={mapsLink}
                      target="_blank"
                      rel="noreferrer"
                      className="font-medium text-emerald-700 hover:underline dark:text-emerald-400"
                    >
                      在 Google 地圖查看位置
                    </a>
                  ) : (
                    "目前沒有位置資料。"
                  )}
                </div>
              )}
            </div>
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <TransitCard
                kind="mrt"
                label="最近捷運"
                name={detail.mrt_station?.name ?? null}
                distance={detail.mrt_station?.distance_m ?? null}
              />
              <TransitCard
                kind="bus"
                label="最近公車站牌"
                name={detail.bus_stop?.name ?? null}
                distance={detail.bus_stop?.distance_m ?? null}
              />
            </div>
            <p className="mt-3 text-[13px] leading-5 text-slate-500 dark:text-slate-400">
              距離為房源座標到站點的直線距離（不是步行距離）；本站未提供步行時間。
            </p>
          </Section>

          <Section
            id="features"
            title="設備與家具"
            description={isLandlord ? "房東提供與照片辨識分開呈現；未提供或未偵測都不等於沒有。" : "591 刊登標示與照片辨識分開呈現；未標示或未偵測都不等於沒有。"}
          >
            <div className="space-y-5">
              {isLandlord && <p className="text-sm text-slate-500">
                {detail.review_status === "confirmed" ? "房東已儲存的確認清單"
                  : detail.review_status === "stale" ? "先前確認清單（資料已更新，需重新確認）"
                    : "刊登資訊及照片辨識（尚未經房東確認）"}
              </p>}
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500 dark:text-slate-400">
                <span>
                  <span className="font-semibold text-emerald-700 dark:text-emerald-400">
                    {isLandlord ? "房東刊登" : "591"}
                  </span>{" "}
                  = {isLandlord ? "房東提供" : "刊登標示"}
                </span>
                <span>
                  <span className="font-semibold text-amber-700 dark:text-amber-300">
                    照片
                  </span>{" "}
                  = AI 標記，並非 100% 正確
                </span>
              </div>
              {visibleFeatures.length > 0 ? (
                <FeatureGrid
                  items={visibleFeatures}
                  evidenceFresh={evidenceFresh}
                  galleryPositions={galleryPositions}
                  onOpenPhoto={openEvidence}
                />
              ) : (
                <p className="rounded-xl bg-slate-50/70 px-4 py-3 text-sm text-slate-600 dark:bg-white/5 dark:text-slate-300">
                  {isLandlord ? "房東未提供設備，照片也尚未辨識出家具。" : "591 刊登未標示設備，照片也尚未辨識出家具。"}
                </p>
              )}
              <div className="border-t border-slate-100 pt-4 dark:border-white/10">
                <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
                  <svg
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth={1.8}
                    className="h-4 w-4 shrink-0 text-slate-400 dark:text-slate-500"
                    aria-hidden="true"
                  >
                    <path d="M12 3l7 3v6c0 4.2-2.9 7.6-7 9-4.1-1.4-7-4.8-7-9V6l7-3z" />
                    <path d="M9 12l2 2 4-4" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                  租屋限制
                </h3>
                {rulesItems.length > 0 ? (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {rulesItems.map((item) => (
                      <span
                        key={item.key}
                        className="badge bg-emerald-50 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300"
                      >
                        {item.name}
                      </span>
                    ))}
                  </div>
                ) : (
                  <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
                    {isLandlord ? "房東未提供可開伙／可養寵物資訊（不代表禁止）。" : "591 未標示可開伙／可養寵物（不代表禁止）。"}
                  </p>
                )}
                {rulesItems.length > 0 && missingRules.length > 0 && (
                  <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                    未標示：{missingRules.join("、")}（不代表禁止）。
                  </p>
                )}
                <p className="mt-2 text-[13px] leading-5 text-slate-500 dark:text-slate-400">
                  其他租屋限制（性別、戶籍等）尚未提供。
                </p>
              </div>
            </div>

            <div className="mt-4 space-y-2">
              {!detail.inferred && (
                <p className="text-[13px] leading-5 text-slate-500 dark:text-slate-400">
                  這間房屋尚未完成照片辨識，家具狀態未知。
                </p>
              )}
              {!meta && !isLandlord && (
                <p className="text-[13px] leading-5 text-slate-500 dark:text-slate-400">
                  家具名稱資料載入失敗，照片辨識項目暫時無法顯示。
                </p>
              )}
              {detail.inferred && (meta || isLandlord) && (
                <a
                  href="#ai"
                  className="inline-flex text-sm font-medium text-emerald-700 underline-offset-4 hover:underline dark:text-emerald-400"
                >
                  查看 AI 辨識證據 ↓
                </a>
              )}
            </div>
          </Section>

          <Section
            id="comparison"
            title="綜合比較"
            description="百分位只代表與同類的相對位置，不是房屋的絕對品質分數。"
          >
            {radar && radarAxes.length >= 3 ? (
              <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:items-center">
                <RadarChart axes={radarAxes} formatValue={formatAxisValue} />
                <div className="space-y-3">
                  {radar.axes.map((axis) => (
                    <RadarAxisRow key={axis.key} axis={axis} isLandlord={isLandlord} />
                  ))}
                  <p className="text-sm leading-6 text-slate-600 dark:text-slate-300">
                    與 {radar.cohort.label} 的{" "}
                    {radar.cohort.sample_size.toLocaleString()} 間房屋比較
                    {radar.cohort.fallback ? "（已放寬比較範圍）" : ""}。50 =
                    同類中位數。
                  </p>
                  <Disclosure title="查看評分說明">
                    <ul className="space-y-1.5">
                      <li>
                        租金、每坪租金、捷運距離越低越好；空間與設備越高越好。
                      </li>
                      <li>百分位是相對位置，不是房屋的絕對品質分數。</li>
                      {radarMissing.length > 0 && (
                        <li>
                          缺少 {radarMissing.join("、")} 資料，未列入雷達圖。
                        </li>
                      )}
                      <li>設備數以{isLandlord ? "房東提供資訊" : "591 刊登標示"}計算；照片辨識未計入。</li>
                      <li>
                        比較範圍：{radar.cohort.label}，共{" "}
                        {radar.cohort.sample_size.toLocaleString()} 間
                        {radar.cohort.fallback ? "（已放寬）" : ""}。
                      </li>
                    </ul>
                  </Disclosure>
                </div>
              </div>
            ) : (
              <p className="rounded-xl bg-slate-50/70 px-4 py-3 text-sm text-slate-600 dark:bg-white/5 dark:text-slate-300">
                同類比較資料不足（可用維度少於 3 項或少於 30 間同類），暫不顯示雷達圖。
              </p>
            )}
          </Section>

          <Section
            id="ai"
            title="AI 家具辨識"
            description="照片為 AI 標記，並非 100% 正確。"
          >
            {isLandlord && <p className="mb-3 text-sm text-slate-500">以下為照片辨識結果，與房東儲存的設備確認清單分開呈現。</p>}
            {!meta && !isLandlord ? (
              <p className="rounded-xl bg-slate-50/70 px-4 py-3 text-sm text-slate-600 dark:bg-white/5 dark:text-slate-300">
                家具名稱資料載入失敗，請重新整理。
              </p>
            ) : !detail.inferred ? (
              <p className="rounded-xl bg-slate-50/70 px-4 py-3 text-sm text-slate-600 dark:bg-white/5 dark:text-slate-300">
                {isLandlord && detail.analysis_status === "done"
                  ? "照片辨識已完成，但目前照片的完整辨識證據暫時無法取得。"
                  : isLandlord && detail.analysis_status === "failed"
                    ? "照片辨識未成功，請參考房東提供的設備資訊，並於看屋時確認。"
                    : "這間房屋尚未完成照片辨識，家具狀態未知。"}
              </p>
            ) : (
              <>
                {!evidenceFresh && (
                  <p className="rounded-xl bg-amber-50 px-4 py-3 text-sm text-amber-800 ring-1 ring-amber-200 dark:bg-amber-500/10 dark:text-amber-200 dark:ring-amber-500/30">
                    照片數量在辨識後有變動，辨識證據可能對應不到目前照片，因此暫不提供照片跳轉。
                  </p>
                )}
                {detectedPhotos.length === 0 ? (
                  <p className="rounded-xl bg-slate-50/70 px-4 py-3 text-sm text-slate-600 dark:bg-white/5 dark:text-slate-300">
                    已完成照片辨識，但沒有足夠證據辨識出家具；不代表沒有。
                  </p>
                ) : (
                  <div className="grid gap-2 sm:grid-cols-2">
                    {detectedPhotos.map((item) => {
                      const photos = item.evidence.filter((entry) =>
                        galleryPositions.has(entry.position)
                      );
                      const best = photos[0];
                      return (
                        <div
                          key={item.key}
                          className="rounded-xl bg-slate-50/70 p-3 dark:bg-white/5"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="text-sm font-medium text-slate-900 dark:text-slate-100">
                              {item.name}
                            </span>
                            <FeatureState
                              state="review"
                              source="AI 照片標記，並非 100% 正確"
                            >
                              確認
                            </FeatureState>
                          </div>
                          {evidenceFresh && best ? (
                            <div className="mt-2 flex flex-wrap items-center gap-2">
                              <button
                                type="button"
                                className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs font-medium text-slate-700 transition hover:border-slate-400 hover:bg-slate-50 dark:border-night-border dark:bg-night-card dark:text-slate-200 dark:hover:bg-white/10"
                                onClick={() =>
                                  openEvidence(best.position, item.name)
                                }
                              >
                                查看第 {best.position} 張照片
                              </button>
                              {photos.length > 1 && (
                                <span className="text-xs text-slate-500 dark:text-slate-400">
                                  共 {photos.length} 張證據
                                </span>
                              )}
                            </div>
                          ) : (
                            <p className="mt-2 text-[13px] leading-5 text-slate-500 dark:text-slate-400">
                              {photos.length > 0
                                ? "照片位置可能已變動，暫不提供跳轉。"
                                : "沒有可直接查看的照片。"}
                            </p>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </>
            )}
          </Section>

          <Section id="description" title={isLandlord ? "房屋描述與屋主聯絡資訊" : "房屋描述與原始刊登"}>
            {detail.description ? (
              <>
                <div
                  ref={descriptionRef}
                  id="listing-description"
                  className={`relative ${
                    descriptionExpanded ? "" : "max-h-44 overflow-hidden"
                  }`}
                >
                  <div className="space-y-3 text-[15px] leading-7 text-slate-700 dark:text-slate-300 [&_a]:break-words [&_a]:text-emerald-700 [&_a]:underline [&_a]:underline-offset-2 [&_h1]:text-base [&_h1]:font-semibold [&_h2]:text-base [&_h2]:font-semibold [&_h3]:text-sm [&_h3]:font-semibold [&_li]:pl-1 [&_ol]:list-decimal [&_ol]:space-y-1 [&_ol]:pl-5 [&_p]:whitespace-pre-line [&_strong]:font-semibold [&_ul]:list-disc [&_ul]:space-y-1 [&_ul]:pl-5 dark:[&_a]:text-emerald-400">
                    <ReactMarkdown
                      components={{
                        a: ({ href, children }) => (
                          <a
                            href={href}
                            target="_blank"
                            rel="noreferrer noopener"
                          >
                            {children}
                          </a>
                        ),
                      }}
                    >
                      {detail.description}
                    </ReactMarkdown>
                  </div>
                  {!descriptionExpanded && descriptionOverflows && (
                    <div
                      aria-hidden="true"
                      className="pointer-events-none absolute inset-x-0 bottom-0 h-16 bg-gradient-to-t from-white dark:from-night-card"
                    />
                  )}
                </div>
                {descriptionOverflows && (
                  <button
                    type="button"
                    className="btn btn-ghost mt-3 px-3 py-1.5 text-xs"
                    aria-expanded={descriptionExpanded}
                    aria-controls="listing-description"
                    onClick={() =>
                      setDescriptionExpanded((current) => !current)
                    }
                  >
                    {descriptionExpanded ? "收合內容" : "展開全文"}
                    <svg
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth={1.8}
                      className={`h-4 w-4 transition ${
                        descriptionExpanded ? "rotate-180" : ""
                      }`}
                      aria-hidden="true"
                    >
                      <path
                        d="m6 9 6 6 6-6"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      />
                    </svg>
                  </button>
                )}
              </>
            ) : (
              <p className="text-sm text-slate-600 dark:text-slate-300">
                尚未提供房屋描述。
              </p>
            )}
            {isLandlord && detail.landlord_contact && <div><h3 className="mt-5 text-sm font-semibold text-forest dark:text-cream">屋主聯絡方式</h3><dl aria-label="屋主聯絡資訊" className="mt-5 grid gap-x-6 gap-y-3 border-t border-slate-100 pt-4 sm:grid-cols-2 dark:border-white/10">
              <Fact label="聯絡人" value={detail.landlord_contact.name} />
              <div><dt className="text-xs font-medium text-slate-500">聯絡電話</dt><dd className="mt-1"><a className="text-sm text-forest underline dark:text-cream" href={`tel:${detail.landlord_contact.phone}`}>{detail.landlord_contact.phone}</a></dd></div>
              <Fact label="聯絡身分" value={detail.landlord_contact.role === "agent" ? "代理人" : "房東本人"} />
              {detail.landlord_contact.hours && <Fact label="方便聯絡時間" value={detail.landlord_contact.hours} />}
            </dl></div>}
            <dl className="mt-5 grid gap-x-6 gap-y-3 border-t border-slate-100 pt-4 sm:grid-cols-2 dark:border-white/10">
              <Fact label="資料來源" value={isLandlord ? "房東自行刊登" : "591 租屋網（固定資料快照）"} />
              <Fact label="資料日期" value={dataDate} />
              {!isLandlord && <div className="sm:col-span-2">
                <dt className="text-xs font-medium text-slate-500 dark:text-slate-400">
                  原始刊登
                </dt>
                <dd className="mt-1">
                  {!isLandlord && detail.source_url ? (
                    <SourceLink href={detail.source_url} variant="soft" />
                  ) : (
                    <span className="text-sm text-slate-600 dark:text-slate-300">
                      尚未提供
                    </span>
                  )}
                </dd>
              </div>}
            </dl>
            <p className="mt-3 text-[13px] leading-5 text-slate-500 dark:text-slate-400">
              {isLandlord ? "本房源由房東自行刊登，未提供的資訊請於看屋時確認。" : "本站不代為聯絡，也不保證刊登仍可出租；未顯示的費用欄位代表 591 刊登未提供，押金與租期請以原始刊登為準；地址為地理編碼結果。"}
            </p>
          </Section>
        </div>
      </div>

      <aside className="detail-help card flex flex-wrap items-center justify-between gap-5 overflow-hidden p-5 sm:p-6" aria-label="AI 租屋助手">
        <div className="flex items-center gap-4">
          <img src="/home/cat-peek.webp" alt="" width={800} height={476} className="h-20 w-28 shrink-0 object-contain sm:h-24 sm:w-40" />
          <div>
            <p className="font-display text-xl font-black text-forest sm:text-2xl dark:text-cream">還想知道什麼？<br />問問 WOW 貓</p>
            <p className="mt-2 text-xs text-forest/70 dark:text-cream/70">租屋條件、生活機能，陪你一起想。</p>
          </div>
        </div>
        <Link href="/assistant" className="btn btn-primary rounded-full px-6 py-3">AI 小助手 <span aria-hidden="true">→</span></Link>
      </aside>

      <Toast message={toast} className="bottom-28 md:bottom-6" />

      <div className="fixed inset-x-0 bottom-0 z-30 border-t border-slate-200 bg-white/95 px-3 pb-[calc(0.5rem+env(safe-area-inset-bottom))] pt-2 backdrop-blur md:hidden dark:border-night-border dark:bg-night/95">
        <div className="mx-auto flex max-w-7xl items-center gap-2">
          <div className="min-w-0 flex-1">
            <p className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
              月租金
            </p>
            <p className="truncate text-base font-bold text-emerald-700 dark:text-emerald-400">
              {rent === null ? "尚未提供" : `${rent.toLocaleString()} 元`}
            </p>
          </div>
          <FavoriteButton
            compact
            saved={saved}
            disabled={detail.delisted && !saved}
            onClick={toggleFavorite}
          />
          <CompareButton
            compact
            inCompare={inCompare}
            disabled={detail.delisted && !inCompare}
            onClick={toggleCompare}
          />
          {!isLandlord && <SourceLink compact href={detail.source_url} />}
        </div>
      </div>

      <dialog
        ref={previewRef}
        aria-label="房屋照片預覽"
        onClose={() => {
          setPreviewIndex(null);
          setPreviewNote(null);
        }}
        onKeyDown={(event) => {
          if (event.key === "ArrowLeft") {
            event.preventDefault();
            stepPreview(-1);
          } else if (event.key === "ArrowRight") {
            event.preventDefault();
            stepPreview(1);
          }
        }}
        onClick={(event) => {
          if (event.target === event.currentTarget) event.currentTarget.close();
        }}
        className="!m-auto w-[calc(100vw-2rem)] max-w-5xl bg-transparent p-0 backdrop:bg-slate-950/80 dark:backdrop:bg-black/85"
      >
        {preview && (
          <div className="card relative mx-auto w-fit max-w-full p-2 shadow-2xl sm:p-3">
            <img
              src={preview.url}
              alt={preview.alt}
              className="mx-auto max-h-[78vh] w-auto max-w-full rounded-xl bg-slate-100 object-contain dark:bg-night-soft"
            />
            <button
              type="button"
              onClick={() => previewRef.current?.close()}
              aria-label="關閉照片預覽"
              className="btn btn-ghost absolute right-4 top-4 h-11 w-11 bg-white/90 px-0 py-0 shadow-md backdrop-blur dark:bg-night-card/90"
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
            {gallery.length > 1 && (
              <>
                <button
                  type="button"
                  onClick={() => stepPreview(-1)}
                  disabled={previewIndex === 0}
                  aria-label="上一張照片"
                  className="btn btn-ghost absolute left-2 top-1/2 h-11 w-11 -translate-y-1/2 rounded-full bg-white/90 px-0 py-0 shadow-md backdrop-blur dark:bg-night-card/90 sm:left-4"
                >
                  <svg
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth={1.8}
                    className="h-5 w-5"
                    aria-hidden="true"
                  >
                    <path d="m15 18-6-6 6-6" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                </button>
                <button
                  type="button"
                  onClick={() => stepPreview(1)}
                  disabled={previewIndex === gallery.length - 1}
                  aria-label="下一張照片"
                  className="btn btn-ghost absolute right-2 top-1/2 h-11 w-11 -translate-y-1/2 rounded-full bg-white/90 px-0 py-0 shadow-md backdrop-blur dark:bg-night-card/90 sm:right-4"
                >
                  <svg
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth={1.8}
                    className="h-5 w-5"
                    aria-hidden="true"
                  >
                    <path d="m9 18 6-6-6-6" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                </button>
              </>
            )}
            <div className="mt-2 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 px-2 pb-1 text-center">
              <span
                aria-live="polite"
                className="rounded-full border border-slate-300 bg-white/90 px-3 py-1 text-xs font-medium tabular-nums text-slate-700 shadow-sm backdrop-blur dark:border-night-border dark:bg-night-card/90 dark:text-slate-200"
              >
                {(previewIndex ?? 0) + 1} / {gallery.length}
              </span>
              {previewNote && (
                <span className="text-xs font-medium text-slate-600 dark:text-slate-300">
                  {previewNote}
                </span>
              )}
            </div>
          </div>
        )}
      </dialog>
    </article>
  );
}

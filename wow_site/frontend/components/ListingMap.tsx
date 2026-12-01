"use client";

import Image from "next/image";
import { useEffect, useRef, useState } from "react";
import { importLibrary } from "@googlemaps/js-api-loader";
import {
  MarkerClusterer,
  SuperClusterAlgorithm,
  type Renderer,
} from "@googlemaps/markerclusterer";
import { ensureGoogleMaps, GOOGLE_MAPS_MAP_ID } from "@/lib/google-maps";
import type { MapBounds, MapMarker } from "@/lib/types";

const TAIPEI = { lat: 25.0478, lng: 121.5319 };
// 停止拖曳／縮放後才重搜，避免每一格 zoom 都打一次 API。
const IDLE_DEBOUNCE_MS = 600;
// 程式移動地圖後的一段時間內忽略 idle，避免自己觸發重搜。
const PROGRAMMATIC_GUARD_MS = 1200;

function toBounds(bounds: google.maps.LatLngBounds): MapBounds {
  return {
    north: bounds.getNorthEast().lat(),
    east: bounds.getNorthEast().lng(),
    south: bounds.getSouthWest().lat(),
    west: bounds.getSouthWest().lng(),
  };
}

const clusterRenderer: Renderer = {
  render: ({ count, position }) => {
    const element = document.createElement("div");
    element.className = "wow-cluster";
    element.textContent = String(count);
    return new google.maps.marker.AdvancedMarkerElement({
      position,
      content: element,
      zIndex: Number(google.maps.Marker.MAX_ZINDEX) + count,
    });
  },
};

function priceMarker(marker: MapMarker) {
  const element = document.createElement("div");
  element.className = "wow-price-marker";
  element.textContent = `$${marker.rent.toLocaleString()}`;
  if (marker.approximate) element.dataset.approx = "true";
  return element;
}

export type ListingMapProps = {
  markers: MapMarker[];
  loading: boolean;
  truncated: boolean;
  selectedId: number | null;
  hoveredId: number | null;
  /** 從列表點選時把地圖移到該房源（nonce 讓同一筆可以重複觸發）。 */
  focus: { id: number; nonce: number } | null;
  /** 地圖要沿用網址裡的範圍時傳入，只在第一次定位時使用。 */
  initialBounds: MapBounds | null;
  /** 字串一變就把地圖重新框到所有標記（例如換行政區、清除地圖範圍）。 */
  fitKey?: string;
  visible: boolean;
  onSelect: (id: number | null) => void;
  onViewportChange: (bounds: MapBounds) => void;
  onViewDetail: (id: number) => void;
};

export function ListingMap({
  markers,
  loading,
  truncated,
  selectedId,
  hoveredId,
  focus,
  initialBounds,
  fitKey = "",
  visible,
  onSelect,
  onViewportChange,
  onViewDetail,
}: ListingMapProps) {
  const holder = useRef<HTMLDivElement>(null);
  const map = useRef<google.maps.Map | null>(null);
  const clusterer = useRef<MarkerClusterer | null>(null);
  const markerObjects = useRef(
    new Map<number, google.maps.marker.AdvancedMarkerElement>()
  );
  const markerElements = useRef(new Map<number, HTMLElement>());
  const suppressUntil = useRef(0);
  const userMoved = useRef(false);
  const idleTimer = useRef<number | null>(null);
  const skipIdle = useRef(0);
  const pendingFit = useRef(true);
  const appliedFocus = useRef(0);
  const firstBounds = useRef(initialBounds);
  const selectRef = useRef(onSelect);
  const viewportRef = useRef(onViewportChange);
  selectRef.current = onSelect;
  viewportRef.current = onViewportChange;

  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!ensureGoogleMaps()) {
      setError("尚未設定 Google Maps API Key，地圖無法載入。");
      return;
    }
    let cancelled = false;

    void (async () => {
      try {
        const { Map } = await importLibrary("maps");
        await importLibrary("marker");
        if (cancelled || !holder.current) return;

        const instance = new Map(holder.current, {
          mapId: GOOGLE_MAPS_MAP_ID,
          center: TAIPEI,
          zoom: 12,
          mapTypeControl: false,
          streetViewControl: false,
          fullscreenControl: false,
          clickableIcons: false,
        });
        // 建立地圖時的 zoom/idle 不是使用者操作，先擋掉。
        suppressUntil.current = Date.now() + PROGRAMMATIC_GUARD_MS;
        instance.addListener("dragstart", () => {
          userMoved.current = true;
        });
        instance.addListener("zoom_changed", () => {
          if (Date.now() < suppressUntil.current) return;
          userMoved.current = true;
        });
        instance.addListener("click", () => selectRef.current(null));
        instance.addListener("idle", () => {
          // 沒拖曳／縮放前（含初始載入）不套用視窗範圍，否則會把預設台北視角當成篩選。
          if (!userMoved.current) return;
          // 自己移動地圖（fitBounds / panTo）會產生 idle，不能當成使用者操作。
          if (skipIdle.current > 0) {
            skipIdle.current -= 1;
            return;
          }
          if (Date.now() < suppressUntil.current) return;
          if (idleTimer.current) window.clearTimeout(idleTimer.current);
          idleTimer.current = window.setTimeout(() => {
            const bounds = instance.getBounds();
            if (bounds) viewportRef.current(toBounds(bounds));
          }, IDLE_DEBOUNCE_MS);
        });
        map.current = instance;
        setReady(true);
      } catch {
        if (!cancelled) {
          setError("地圖載入失敗，請確認網路與 Google Maps API 權限。");
        }
      }
    })();

    return () => {
      cancelled = true;
      if (idleTimer.current) window.clearTimeout(idleTimer.current);
      clusterer.current?.setMap(null);
      clusterer.current = null;
      map.current = null;
    };
  }, []);

  // 換行政區或清除地圖範圍時，等新標記進來再重新框住，避免先框到舊資料。
  useEffect(() => {
    pendingFit.current = true;
  }, [fitKey]);

  // 標記重建：只換掉整批資料時重建，選取／hover 由下面單獨處理。
  useEffect(() => {
    const instance = map.current;
    if (!instance || !ready) return;

    for (const object of markerObjects.current.values()) object.map = null;
    markerObjects.current.clear();
    markerElements.current.clear();

    const objects = markers.map((marker) => {
      const element = priceMarker(marker);
      const object = new google.maps.marker.AdvancedMarkerElement({
        position: { lat: marker.latitude, lng: marker.longitude },
        content: element,
        title: `${marker.district} $${marker.rent.toLocaleString()}`,
      });
      object.addListener("gmp-click", () => selectRef.current(marker.id));
      markerObjects.current.set(marker.id, object);
      markerElements.current.set(marker.id, element);
      return object;
    });

    clusterer.current?.clearMarkers();
    clusterer.current?.setMap(null);
    clusterer.current = new MarkerClusterer({
      map: instance,
      markers: objects,
      renderer: clusterRenderer,
      algorithm: new SuperClusterAlgorithm({ maxZoom: 15, radius: 60 }),
    });

    if (objects.length > 0 && pendingFit.current) {
      pendingFit.current = false;
      skipIdle.current = 1;
      suppressUntil.current = Date.now() + PROGRAMMATIC_GUARD_MS;
      const bounds = new google.maps.LatLngBounds();
      if (firstBounds.current) {
        const { north, south, east, west } = firstBounds.current;
        bounds.extend({ lat: south, lng: west });
        bounds.extend({ lat: north, lng: east });
        firstBounds.current = null;
      } else {
        for (const marker of markers) {
          bounds.extend({ lat: marker.latitude, lng: marker.longitude });
        }
      }
      instance.fitBounds(bounds);
    }
  }, [markers, ready]);

  useEffect(() => {
    for (const [id, element] of markerElements.current) {
      element.dataset.active = id === selectedId ? "true" : "false";
      element.dataset.hover = id === hoveredId ? "true" : "false";
    }
  }, [selectedId, hoveredId, markers]);

  useEffect(() => {
    const instance = map.current;
    if (!instance || !focus || appliedFocus.current === focus.nonce) return;
    const target = markerObjects.current.get(focus.id);
    // 標記還沒載入就先略過，等 markers 到位再試一次。
    if (!target?.position) return;
    appliedFocus.current = focus.nonce;
    suppressUntil.current = Date.now() + PROGRAMMATIC_GUARD_MS;
    instance.panTo(target.position);
    instance.setZoom(15);
    selectRef.current(focus.id);
  }, [focus, markers]);

  // 從列表模式切回來時容器才會有尺寸，需要通知地圖重新計算。
  useEffect(() => {
    if (visible && map.current) {
      google.maps.event.trigger(map.current, "resize");
    }
  }, [visible]);

  const selected = markers.find((marker) => marker.id === selectedId) ?? null;

  return (
    <div className="relative h-full min-h-[320px] w-full overflow-hidden rounded-2xl border border-slate-200 bg-slate-100 dark:border-night-border dark:bg-night-card">
      <div ref={holder} className="h-full w-full" />

      <button
        type="button"
        className="btn btn-primary absolute left-1/2 top-3 z-10 -translate-x-1/2 px-3 py-1.5 text-xs shadow-lg"
        onClick={() => {
          const bounds = map.current?.getBounds();
          if (bounds) {
            suppressUntil.current = Date.now() + PROGRAMMATIC_GUARD_MS;
            onViewportChange(toBounds(bounds));
          }
        }}
      >
        搜尋這個區域
      </button>

      {(!ready || loading) && (
        <div
          role="status"
          className={`pointer-events-none absolute inset-x-0 top-0 z-20 h-1 overflow-hidden bg-emerald-100 dark:bg-emerald-500/20 ${
            loading ? "opacity-100" : "opacity-0"
          }`}
        >
          <div className="h-full w-1/3 animate-pulse bg-emerald-600 dark:bg-emerald-400" />
        </div>
      )}

      {!ready && (
        <div className="absolute inset-0 z-10 flex items-center justify-center bg-slate-100/90 text-sm text-slate-500 dark:bg-night-card/90 dark:text-slate-400">
          {error || "地圖載入中…"}
        </div>
      )}

      {truncated && ready && (
        <p className="absolute left-3 top-14 z-10 rounded-lg bg-amber-50/95 px-3 py-1.5 text-[11px] font-medium text-amber-900 shadow-sm ring-1 ring-amber-200 dark:bg-amber-500/15 dark:text-amber-200 dark:ring-amber-500/30">
          此區域房源過多，僅顯示部分標記，請放大地圖。
        </p>
      )}

      {ready && !loading && markers.length === 0 && (
        <div className="absolute inset-0 z-10 flex items-center justify-center p-6">
          <div className="rounded-xl bg-white/95 px-5 py-4 text-center shadow-lg dark:bg-night-card/95">
            <p className="text-sm font-medium text-slate-800 dark:text-slate-100">
              此區域沒有符合條件的房源
            </p>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              移動地圖到其他區域，或調整左側篩選條件。
            </p>
          </div>
        </div>
      )}

      {selected && (
        <div className="absolute bottom-3 left-3 z-10 w-[min(17rem,calc(100%-1.5rem))] overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xl dark:border-night-border dark:bg-night-card">
          {selected.image_url ? (
            <Image
              src={selected.image_url}
              alt={`${selected.district} 房源`}
              width={272}
              height={112}
              className="h-28 w-full object-cover"
            />
          ) : (
            <div className="flex h-28 items-center justify-center bg-slate-100 text-xs text-slate-400 dark:bg-white/5">
              沒有照片
            </div>
          )}
          <div className="space-y-1.5 p-3">
            <p className="text-lg font-bold text-emerald-800 dark:text-emerald-400">
              ${selected.rent.toLocaleString()}
              <span className="ml-1 text-xs font-normal text-slate-500 dark:text-slate-400">
                / 月
              </span>
            </p>
            <p className="text-xs text-slate-600 dark:text-slate-300">
              {[
                selected.district,
                selected.area_ping ? `${selected.area_ping} 坪` : null,
                selected.rental_type,
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
            {selected.amenities.length > 0 && (
              <p className="truncate text-[11px] text-slate-500 dark:text-slate-400">
                {selected.amenities.join("、")}
              </p>
            )}
            {selected.approximate && (
              <p className="text-[11px] text-amber-700 dark:text-amber-400">
                位置為推估值，非精確地址。
              </p>
            )}
            <button
              type="button"
              className="btn btn-primary mt-1 w-full px-3 py-1.5 text-xs"
              onClick={() => onViewDetail(selected.id)}
            >
              查看詳情
            </button>
          </div>
          <button
            type="button"
            aria-label="關閉預覽"
            className="absolute right-2 top-2 flex h-6 w-6 items-center justify-center rounded-full bg-white/90 text-slate-600 shadow dark:bg-night-card/90 dark:text-slate-300"
            onClick={() => onSelect(null)}
          >
            ×
          </button>
        </div>
      )}
    </div>
  );
}

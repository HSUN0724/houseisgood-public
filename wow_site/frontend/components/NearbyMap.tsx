"use client";

import { useEffect, useRef, useState } from "react";
import { importLibrary } from "@googlemaps/js-api-loader";
import { ensureGoogleMaps, GOOGLE_MAPS_MAP_ID } from "@/lib/google-maps";
import {
  categoryOf,
  type Facility,
  type LatLng,
  type NearbyCategoryKey,
} from "@/lib/nearby";
import {
  nimbyCategoryOf,
  type NearbyNimby,
} from "@/lib/nimby";

export type NearbyMapStatus = "loading" | "ready" | "error";

export type NearbyMapProps = {
  center: LatLng;
  radius: number;
  category: NearbyCategoryKey | null;
  facilities: Facility[];
  selectedId: string | null;
  /** 點清單時遞增 nonce，同一筆也能重新定位。 */
  focus: { id: string; nonce: number } | null;
  approximate: boolean;
  /** 已依目前半徑過濾的嫌惡設施（開關關閉時為空陣列）。 */
  nimby: NearbyNimby[];
  selectedNimbyId: string | null;
  onSelect: (id: string | null) => void;
  onSelectNimby: (id: string | null) => void;
  onStatus: (status: NearbyMapStatus) => void;
};

function zoomForRadius(radius: number): number {
  return radius <= 500 ? 16 : radius <= 1000 ? 15 : 14;
}

function iconElement(className: string, paths: string[]): HTMLDivElement {
  const element = document.createElement("div");
  element.className = className;
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "2");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  for (const path of paths) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", "path");
    node.setAttribute("d", path);
    svg.appendChild(node);
  }
  element.appendChild(svg);
  return element;
}

function listingElement(approximate: boolean): HTMLDivElement {
  const element = document.createElement("div");
  element.className = "wow-listing-marker";
  element.textContent = "房源";
  if (approximate) element.dataset.approx = "true";
  return element;
}

export function NearbyMap({
  center,
  radius,
  category,
  facilities,
  selectedId,
  focus,
  approximate,
  nimby,
  selectedNimbyId,
  onSelect,
  onSelectNimby,
  onStatus,
}: NearbyMapProps) {
  const holder = useRef<HTMLDivElement | null>(null);
  const map = useRef<google.maps.Map | null>(null);
  const circle = useRef<google.maps.Circle | null>(null);
  const listing = useRef<google.maps.marker.AdvancedMarkerElement | null>(null);
  const markers = useRef(
    new Map<string, google.maps.marker.AdvancedMarkerElement>()
  );
  const elements = useRef(new Map<string, HTMLElement>());
  const nimbyMarkers = useRef(
    new Map<string, google.maps.marker.AdvancedMarkerElement>()
  );
  const nimbyElements = useRef(new Map<string, HTMLElement>());
  const selectRef = useRef(onSelect);
  const nimbySelectRef = useRef(onSelectNimby);
  const statusRef = useRef(onStatus);
  selectRef.current = onSelect;
  nimbySelectRef.current = onSelectNimby;
  statusRef.current = onStatus;
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const container = holder.current;
    if (!container) return;
    if (!ensureGoogleMaps()) {
      statusRef.current("error");
      return;
    }
    let cancelled = false;

    void (async () => {
      try {
        const [
          { Map: GoogleMap, Circle },
          { AdvancedMarkerElement },
        ] = await Promise.all([
          importLibrary("maps"),
          importLibrary("marker"),
        ]);
        if (cancelled || !holder.current) return;

        const instance = new GoogleMap(holder.current, {
          mapId: GOOGLE_MAPS_MAP_ID,
          center,
          zoom: zoomForRadius(radius),
          mapTypeControl: false,
          streetViewControl: false,
          fullscreenControl: false,
        });
        instance.addListener("click", () => selectRef.current(null));

        const shape = new Circle({
          map: instance,
          center,
          radius,
          strokeColor: "#1e6b4c",
          strokeOpacity: 0.5,
          strokeWeight: 1.5,
          fillColor: "#123d2c",
          fillOpacity: 0.07,
          clickable: false,
        });

        listing.current = new AdvancedMarkerElement({
          map: instance,
          position: center,
          content: listingElement(approximate),
          title: "房源位置",
          zIndex: 10,
        });

        map.current = instance;
        circle.current = shape;
        setReady(true);
        statusRef.current("ready");

        const bounds = shape.getBounds();
        if (bounds) instance.fitBounds(bounds, 24);
      } catch {
        if (cancelled) return;
        statusRef.current("error");
        setReady(false);
      }
    })();

    return () => {
      cancelled = true;
      for (const marker of markers.current.values()) marker.map = null;
      markers.current.clear();
      elements.current.clear();
      for (const marker of nimbyMarkers.current.values()) marker.map = null;
      nimbyMarkers.current.clear();
      nimbyElements.current.clear();
      if (listing.current) listing.current.map = null;
      circle.current?.setMap(null);
      listing.current = null;
      circle.current = null;
      map.current = null;
    };
    // 只初始化一次；center／radius 的變更由下面各自的 effect 更新。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!ready) return;
    if (listing.current) listing.current.position = center;
    circle.current?.setCenter(center);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [center.lat, center.lng, ready]);

  useEffect(() => {
    if (!ready) return;
    const shape = circle.current;
    const instance = map.current;
    if (!shape || !instance) return;
    shape.setRadius(radius);
    const bounds = shape.getBounds();
    if (bounds) instance.fitBounds(bounds, 24);
    else instance.setZoom(zoomForRadius(radius));
  }, [radius, ready]);

  // 詳細頁也可能開在 dialog 裡，容器尺寸變化時要通知地圖重算。
  useEffect(() => {
    const container = holder.current;
    if (!container || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => {
      const instance = map.current;
      if (!instance) return;
      google.maps.event.trigger(instance, "resize");
      const bounds = circle.current?.getBounds();
      if (bounds) instance.fitBounds(bounds, 24);
    });
    observer.observe(container);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!ready) return;
    const instance = map.current;
    if (!instance) return;

    for (const marker of markers.current.values()) marker.map = null;
    markers.current.clear();
    elements.current.clear();

    const config = categoryOf(category);
    for (const facility of facilities) {
      const element = iconElement("wow-facility-marker", config?.paths ?? []);
      element.dataset.active = facility.id === selectedId ? "true" : "false";
      const marker = new google.maps.marker.AdvancedMarkerElement({
        map: instance,
        position: { lat: facility.latitude, lng: facility.longitude },
        content: element,
        title: facility.name,
        zIndex: 5,
      });
      marker.addListener("gmp-click", () => selectRef.current(facility.id));
      markers.current.set(facility.id, marker);
      elements.current.set(facility.id, element);
    }
    // selectedId 只影響樣式，交給下一個 effect。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [facilities, category, ready]);

  useEffect(() => {
    for (const [id, element] of elements.current) {
      element.dataset.active = id === selectedId ? "true" : "false";
    }
  }, [selectedId, facilities]);

  useEffect(() => {
    if (!ready) return;
    const instance = map.current;
    if (!instance) return;

    for (const marker of nimbyMarkers.current.values()) marker.map = null;
    nimbyMarkers.current.clear();
    nimbyElements.current.clear();

    for (const site of nimby) {
      const config = nimbyCategoryOf(site.category);
      const element = iconElement("wow-nimby-marker", config.paths);
      element.dataset.active = site.id === selectedNimbyId ? "true" : "false";
      const marker = new google.maps.marker.AdvancedMarkerElement({
        map: instance,
        position: { lat: site.latitude, lng: site.longitude },
        content: element,
        title: `${site.type}：${site.name}`,
        zIndex: 4,
      });
      marker.addListener("gmp-click", () => nimbySelectRef.current(site.id));
      nimbyMarkers.current.set(site.id, marker);
      nimbyElements.current.set(site.id, element);
    }
    // selectedNimbyId 只影響樣式，交給下一個 effect。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nimby, ready]);

  useEffect(() => {
    for (const [id, element] of nimbyElements.current) {
      element.dataset.active = id === selectedNimbyId ? "true" : "false";
    }
  }, [selectedNimbyId, nimby]);

  useEffect(() => {
    if (!ready || !focus) return;
    const marker = markers.current.get(focus.id);
    const instance = map.current;
    const position = marker?.position;
    if (!position || !instance) return;
    instance.panTo(position);
    if ((instance.getZoom() ?? 0) < 15) instance.setZoom(16);
  }, [focus, ready, facilities]);

  return <div ref={holder} className="h-full w-full" />;
}

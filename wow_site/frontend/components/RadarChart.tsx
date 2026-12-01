"use client";

import { useState } from "react";
import type { RadarAxis } from "@/lib/types";

const RINGS = [25, 50, 75, 100];

export function RadarChart({
  axes,
  formatValue,
}: {
  axes: RadarAxis[];
  formatValue: (axis: RadarAxis) => string;
}) {
  const [activeKey, setActiveKey] = useState<string | null>(null);

  if (axes.length < 3) return null;

  const size = 360;
  const center = size / 2;
  const radius = 112;

  function point(index: number, percent: number) {
    const angle = (Math.PI * 2 * index) / axes.length - Math.PI / 2;
    return [
      center + Math.cos(angle) * radius * (percent / 100),
      center + Math.sin(angle) * radius * (percent / 100),
    ] as const;
  }

  function polygon(percent: number) {
    return axes.map((_, index) => point(index, percent).join(",")).join(" ");
  }

  const activeIndex = axes.findIndex((axis) => axis.key === activeKey);
  const activeAxis = activeIndex >= 0 ? axes[activeIndex] : null;
  const activePoint = activeAxis ? point(activeIndex, activeAxis.score ?? 0) : null;
  const activeX = activePoint ? (activePoint[0] / size) * 100 : 0;
  const activeY = activePoint ? (activePoint[1] / size) * 100 : 0;
  const showBelow = activePoint ? activePoint[1] < size * 0.3 : false;

  return (
    <div className="relative mx-auto w-full max-w-sm">
      <svg
        viewBox={`0 0 ${size} ${size}`}
        role="img"
        aria-label={`同類比較雷達圖：${axes
          .map((axis) => `${axis.label}優於 ${axis.score ?? 0}% 同類`)
          .join("，")}`}
        className="mx-auto block h-auto w-full overflow-visible"
        onPointerDown={(event) => {
          if (event.pointerType === "touch") setActiveKey(null);
        }}
      >
        <g className="text-slate-300 dark:text-slate-600">
          {RINGS.map((ring) => (
            <polygon
              key={ring}
              points={polygon(ring)}
              fill="none"
              stroke="currentColor"
              strokeWidth={ring === 50 ? 1.5 : 1}
              strokeDasharray={ring === 50 ? "4 4" : undefined}
              opacity={ring === 50 ? 0.9 : 0.45}
            />
          ))}
          {axes.map((axis, index) => {
            const [x, y] = point(index, 100);
            return (
              <line
                key={axis.key}
                x1={center}
                y1={center}
                x2={x}
                y2={y}
                stroke="currentColor"
                strokeWidth={1}
                opacity={0.35}
              />
            );
          })}
        </g>

        <g className="text-emerald-600 dark:text-emerald-400">
          <polygon
            points={axes
              .map((axis, index) => point(index, axis.score ?? 0).join(","))
              .join(" ")}
            fill="currentColor"
            fillOpacity={0.15}
            stroke="currentColor"
            strokeWidth={2}
            strokeLinejoin="round"
          />
          {axes.map((axis, index) => {
            const [x, y] = point(index, axis.score ?? 0);
            const active = activeKey === axis.key;
            return (
              <g key={axis.key}>
                <circle
                  cx={x}
                  cy={y}
                  r={12}
                  fill="transparent"
                  tabIndex={0}
                  role="img"
                  aria-label={`${axis.label}：${formatValue(axis)}，優於 ${axis.score ?? 0}% 同類`}
                  className="cursor-pointer outline-none"
                  onPointerEnter={(event) => {
                    if (event.pointerType !== "touch") setActiveKey(axis.key);
                  }}
                  onPointerLeave={(event) => {
                    if (event.pointerType !== "touch") setActiveKey(null);
                  }}
                  onPointerDown={(event) => {
                    event.stopPropagation();
                    if (event.pointerType === "touch") {
                      setActiveKey((current) =>
                        current === axis.key ? null : axis.key
                      );
                    }
                  }}
                  onFocus={() => setActiveKey(axis.key)}
                  onBlur={() => setActiveKey(null)}
                  onKeyDown={(event) => {
                    if (event.key === "Escape") setActiveKey(null);
                  }}
                />
                <circle
                  cx={x}
                  cy={y}
                  r={active ? 5 : 3.5}
                  fill="currentColor"
                  stroke={active ? "white" : "none"}
                  strokeWidth={active ? 1.5 : 0}
                  className="pointer-events-none"
                />
              </g>
            );
          })}
        </g>

        {axes.map((axis, index) => {
          const angle = (Math.PI * 2 * index) / axes.length - Math.PI / 2;
          const labelRadius = radius + 24;
          const x = center + Math.cos(angle) * labelRadius;
          const y = center + Math.sin(angle) * labelRadius;
          const anchor = x < center - 8 ? "end" : x > center + 8 ? "start" : "middle";
          const active = activeKey === axis.key;
          return (
            <text
              key={axis.key}
              x={x}
              y={y}
              textAnchor={anchor}
              dominantBaseline="middle"
              fontSize={11}
              fontWeight={active ? 600 : 500}
              fill="currentColor"
              className={
                active
                  ? "text-emerald-700 dark:text-emerald-400"
                  : "text-slate-500 dark:text-slate-400"
              }
            >
              {axis.label}
            </text>
          );
        })}
      </svg>

      {activeAxis && activePoint && (
        <div
          role="tooltip"
          className="pointer-events-none absolute z-20 w-max max-w-[12rem] rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs shadow-lg dark:border-night-border dark:bg-night-card"
          style={{
            left: `clamp(6rem, ${activeX}%, calc(100% - 6rem))`,
            top: `${activeY}%`,
            transform: showBelow
              ? "translate(-50%, 0.75rem)"
              : "translate(-50%, calc(-100% - 0.75rem))",
          }}
        >
          <p className="font-medium text-slate-900 dark:text-slate-100">{activeAxis.label}</p>
          <p className="mt-0.5 text-slate-600 dark:text-slate-300">
            {formatValue(activeAxis)}
          </p>
          <p className="text-emerald-700 dark:text-emerald-400">
            優於 {activeAxis.score ?? 0}% 同類
          </p>
        </div>
      )}
    </div>
  );
}

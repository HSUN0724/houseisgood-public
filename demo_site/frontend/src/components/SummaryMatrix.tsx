import { useState } from "react";
import type { HouseAnalysisSummary } from "../analysis/types";
import { MODEL_COLORS } from "../detectionColors";
import styles from "./SummaryMatrix.module.css";

/** 只讀的「類別 × 模型」彙總矩陣。
 *  - hover 類別名 → 滑鼠旁浮現代表照片 + 全部模型的框
 *  - hover 信心度格 → 浮現代表照片 + 僅該模型的框 */
export default function SummaryMatrix({ summary }: { summary: HouseAnalysisSummary }) {
  const { models, rows } = summary;
  const [hoveredEn, setHoveredEn] = useState<string | null>(null);
  const [hoveredModelId, setHoveredModelId] = useState<string | null>(null);
  const [mouse, setMouse] = useState({ x: 0, y: 0 });

  const hoveredRow = rows.find((r) => r.labelEn === hoveredEn && r.preview) ?? null;
  const visibleBoxes =
    hoveredRow?.preview?.boxes.filter(
      (b) => hoveredModelId == null || b.modelId === hoveredModelId,
    ) ?? [];

  const modelColor = (id: string) => {
    const idx = models.findIndex((m) => m.id === id);
    return MODEL_COLORS[Math.max(idx, 0) % MODEL_COLORS.length];
  };

  // 預覽定位：預設在滑鼠右下，接近底部/右緣時翻轉到另一側，避免超出視窗被截。
  const PREVIEW_W = 480;
  const PREVIEW_H = 360;
  const GAP = 16;
  const left =
    mouse.x + GAP + PREVIEW_W > window.innerWidth
      ? mouse.x - GAP - PREVIEW_W
      : mouse.x + GAP;
  const top =
    mouse.y + GAP + PREVIEW_H > window.innerHeight
      ? mouse.y - GAP - PREVIEW_H
      : mouse.y + GAP;

  return (
    <div>
      {hoveredRow?.preview && (
        <div className={styles.preview} style={{ left, top }}>
          <div className={styles.previewWrap}>
            <img src={hoveredRow.preview.imageUrl} alt={hoveredRow.label} />
            <svg
              viewBox={`0 0 ${hoveredRow.preview.imageWidth} ${hoveredRow.preview.imageHeight}`}
              preserveAspectRatio="xMidYMid meet"
            >
              {visibleBoxes.map((b, i) => {
                const c = modelColor(b.modelId);
                return (
                  <rect
                    key={i}
                    x={b.box[0]}
                    y={b.box[1]}
                    width={Math.max(b.box[2] - b.box[0], 0)}
                    height={Math.max(b.box[3] - b.box[1], 0)}
                    style={{ fill: `${c}22`, stroke: c }}
                    strokeWidth={2}
                    vectorEffect="non-scaling-stroke"
                  />
                );
              })}
            </svg>
          </div>
        </div>
      )}

      {rows.length === 0 ? (
        <div className={styles.empty}>未偵測到物件</div>
      ) : (
        <table className={styles.matrix}>
          <thead>
            <tr>
              <th className={styles.rowHead}>物件</th>
              {models.map((m, i) => (
                <th key={m.id}>
                  <span className={styles.colHead} title={m.label}>
                    <span className={styles.dot} style={{ background: MODEL_COLORS[i % MODEL_COLORS.length] }} />
                    {m.id.replace(/^yolo26/, "")}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr
                key={r.labelEn}
                className={hoveredEn === r.labelEn ? styles.rowHovered : ""}
                onMouseMove={(e) => setMouse({ x: e.clientX, y: e.clientY })}
                onMouseLeave={() => {
                  setHoveredEn(null);
                  setHoveredModelId(null);
                }}
              >
                <td
                  className={styles.rowHead}
                  onMouseEnter={(e) => {
                    setHoveredEn(r.labelEn);
                    setHoveredModelId(null);
                    setMouse({ x: e.clientX, y: e.clientY });
                  }}
                >
                  {r.label}
                </td>
                {models.map((m) => {
                  const c = r.confidences[m.id];
                  const active = hoveredEn === r.labelEn && hoveredModelId === m.id;
                  return (
                    <td
                      key={m.id}
                      className={`${styles.cell} ${active ? styles.cellActive : ""}`}
                      onMouseEnter={(e) => {
                        setHoveredEn(r.labelEn);
                        setHoveredModelId(m.id);
                        setMouse({ x: e.clientX, y: e.clientY });
                      }}
                    >
                      {c != null ? `${Math.round(c * 100)}%` : ""}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

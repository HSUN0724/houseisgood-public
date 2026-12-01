import { useEffect, useRef, useState } from "react";
import type { DetectionBox } from "../api/detection";
import styles from "./DetectionOverlay.module.css";

export interface ModelGroup {
  modelId: string;
  color: string;
  detections: DetectionBox[];
}

interface Props {
  imageWidth: number;
  imageHeight: number;
  groups: ModelGroup[];
  hovered: { modelId: string; labelEn: string } | null;
  onHover: (hover: { modelId: string; labelEn: string } | null) => void;
}

/** 標籤目標的「螢幕上」像素大小，與圖片顯示尺寸無關。 */
const LABEL_PX = 18;

/** 疊在主圖上的偵測框。SVG viewBox 與 object-fit: contain 的縮放規則一致，
 *  故框座標可直接使用原圖像素座標，無需手動換算。
 *
 *  標籤字體（user unit）會依實際渲染縮放反向換算，使螢幕上看起來恆為固定的
 *  像素大小——否則 viewBox 座標系內的字會隨圖片被縮放（放大圖字才看得清）。 */
export default function DetectionOverlay({
  imageWidth,
  imageHeight,
  groups,
  hovered,
  onHover,
}: Props) {
  const svgRef = useRef<SVGSVGElement | null>(null);
  const [scale, setScale] = useState(1);

  useEffect(() => {
    const el = svgRef.current;
    if (!el) return;
    const measure = () => {
      const rect = el.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) return;
      // SVG 用 meet（保留比例、置中），實際縮放取兩軸較小者。
      const s = Math.min(rect.width / imageWidth, rect.height / imageHeight);
      setScale(s > 0 ? s : 1);
    };
    measure();
    const obs = new ResizeObserver(measure);
    obs.observe(el);
    return () => obs.disconnect();
  }, [imageWidth, imageHeight]);

  const fontSize = LABEL_PX / scale;
  const labelDy = 6 / scale;

  return (
    <svg
      ref={svgRef}
      className={styles.overlay}
      viewBox={`0 0 ${imageWidth} ${imageHeight}`}
      preserveAspectRatio="xMidYMid meet"
    >
      {groups.map((group) => (
        <g key={group.modelId}>
          {group.detections.map((d, i) => {
            const [x1, y1, x2, y2] = d.box;
            const active =
              hovered !== null &&
              hovered.modelId === group.modelId &&
              hovered.labelEn === d.label_en;
            return (
              <g
                key={i}
                onMouseEnter={() =>
                  onHover({ modelId: group.modelId, labelEn: d.label_en })
                }
                onMouseLeave={() => onHover(null)}
              >
                <rect
                  className={styles.rect}
                  style={{
                    fill: `${group.color}22`,
                    stroke: group.color,
                    strokeWidth: active ? 4 : 2,
                  }}
                  x={x1}
                  y={y1}
                  width={Math.max(x2 - x1, 0)}
                  height={Math.max(y2 - y1, 0)}
                />
                <text
                  className={styles.label}
                  x={x1}
                  y={Math.max(y1 - labelDy, fontSize)}
                  style={{ fontSize }}
                >
                  {d.label} {Math.round(d.confidence * 100)}%
                </text>
              </g>
            );
          })}
        </g>
      ))}
    </svg>
  );
}

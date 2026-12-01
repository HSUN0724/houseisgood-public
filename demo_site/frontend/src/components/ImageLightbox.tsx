import { useEffect } from "react";
import type { HouseImage } from "../api/types";
import type { AnalyzeResponse, DetectionModelInfo } from "../api/detection";
import { MODEL_COLORS } from "../detectionColors";
import DetectionOverlay from "./DetectionOverlay";
import type { ModelGroup } from "./DetectionOverlay";
import DetectionComparePanel from "./DetectionComparePanel";
import styles from "./ImageLightbox.module.css";

interface Props {
  images: HouseImage[];
  index: number;
  onIndexChange: (i: number) => void;
  onClose: () => void;
  models: DetectionModelInfo[];
  available: boolean;
  selected: string[];
  conf: number;
  results: Record<string, AnalyzeResponse | null>;
  errors: Record<string, string | null>;
  pending: string[];
  hidden: string[];
  hovered: { modelId: string; labelEn: string } | null;
  excludedLabels: string[];
  onToggleModel: (id: string) => void;
  onConfChange: (c: number) => void;
  onAnalyze: () => void;
  onToggleVisibility: (id: string) => void;
  onToggleLabel: (labelEn: string) => void;
  onSetExcludedLabels: (labels: string[]) => void;
  onHover: (h: { modelId: string; labelEn: string } | null) => void;
  onClear: () => void;
}

export default function ImageLightbox({
  images,
  index,
  onIndexChange,
  onClose,
  models,
  available,
  selected,
  conf,
  results,
  errors,
  pending,
  hidden,
  hovered,
  excludedLabels,
  onToggleModel,
  onConfChange,
  onAnalyze,
  onToggleVisibility,
  onToggleLabel,
  onSetExcludedLabels,
  onHover,
  onClear,
}: Props) {
  const current = images[index];

  // 鍵盤：Esc 關閉、←/→ 切圖。
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      else if (e.key === "ArrowLeft")
        onIndexChange((index - 1 + images.length) % images.length);
      else if (e.key === "ArrowRight")
        onIndexChange((index + 1) % images.length);
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [index, images.length, onClose, onIndexChange]);

  // 鎖定背景捲動。
  useEffect(() => {
    const original = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = original;
    };
  }, []);

  // 供 overlay 使用的分組資料。
  // 預設顯示條件：模型未隱藏（列頭勾選）且 類別未被排除（行頭勾選）。
  // 但無論模型隱藏或類別排除，只要滑鼠正 hover 該「模型+類別」的矩陣格，
  // 就臨時顯示其框，方便查看。
  const groups: ModelGroup[] = models
    .filter((m) => m.available)
    .map((m) => {
      const allModels = models.filter((x) => x.available);
      const order = allModels.findIndex((x) => x.id === m.id);
      const result = results[m.id];
      const modelHidden = hidden.includes(m.id);
      return {
        modelId: m.id,
        color: MODEL_COLORS[order % MODEL_COLORS.length],
        detections: (result?.detections ?? []).filter(
          (d) =>
            (!modelHidden && !excludedLabels.includes(d.label_en)) ||
            (hovered !== null &&
              hovered.modelId === m.id &&
              hovered.labelEn === d.label_en),
        ),
      };
    });

  // 有任一模型已回傳結果時，才渲染 overlay；圖片尺寸取自結果。
  const firstResultModel = Object.keys(results).find((id) => results[id] != null);
  const firstResult = firstResultModel ? results[firstResultModel] : null;

  return (
    <div className={styles.backdrop} onClick={onClose}>
      <div className={styles.dialog} onClick={(e) => e.stopPropagation()}>
        <button className={styles.close} onClick={onClose}>
          ✕
        </button>

        <div className={styles.stage}>
          <div className={styles.imageWrap}>
            <img
              className={styles.image}
              src={current.url}
              alt={`圖片 ${index + 1}`}
            />
            {firstResult && (
              <DetectionOverlay
                imageWidth={firstResult.image_width}
                imageHeight={firstResult.image_height}
                groups={groups}
                hovered={hovered}
                onHover={onHover}
              />
            )}
          </div>

          {images.length > 1 && (
            <>
              <button
                className={`${styles.nav} ${styles.prev}`}
                onClick={() => onIndexChange((index - 1 + images.length) % images.length)}
              >
                ‹
              </button>
              <button
                className={`${styles.nav} ${styles.next}`}
                onClick={() => onIndexChange((index + 1) % images.length)}
              >
                ›
              </button>
            </>
          )}

          <div className={styles.thumbs}>
            {images.map((img, i) => (
              <button
                key={`${img.sort_order}-${i}`}
                className={`${styles.thumb} ${i === index ? styles.active : ""}`}
                onClick={() => onIndexChange(i)}
              >
                <img src={img.thumbnail_url} alt="" loading="lazy" />
              </button>
            ))}
          </div>
        </div>

        <aside className={styles.side}>
          {available ? (
            <DetectionComparePanel
              models={models}
              selected={selected}
              conf={conf}
              results={results}
              errors={errors}
              pending={pending}
              hidden={hidden}
              hovered={hovered}
              excludedLabels={excludedLabels}
              onToggleModel={onToggleModel}
              onConfChange={onConfChange}
              onAnalyze={onAnalyze}
              onToggleVisibility={onToggleVisibility}
              onToggleLabel={onToggleLabel}
              onSetExcludedLabels={onSetExcludedLabels}
              onHover={onHover}
              onClear={onClear}
            />
          ) : (
            <div className={styles.unavailable}>偵測功能不可用</div>
          )}
        </aside>
      </div>
    </div>
  );
}

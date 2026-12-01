import { createContext, useCallback, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";
import type { HouseCard } from "../api/types";
import type { DetectionModelInfo, DetectionBox } from "../api/detection";
import { fetchHouseDetail } from "../api/client";
import { analyzeImage } from "../api/detection";
import type { AnalysisProgress, HouseAnalysisSummary, SummaryRow } from "./types";

const STORAGE_KEY = "analysis:selection";

interface AnalysisContextValue {
  selection: HouseCard[];
  addHouse: (house: HouseCard) => void;
  removeHouse: (houseId: string) => void;
  isSelected: (houseId: string) => boolean;
  clearSelection: () => void;
  runResult: HouseAnalysisSummary[] | null;
  runAnalysis: (
    models: DetectionModelInfo[],
    conf: number,
    onProgress: (p: AnalysisProgress) => void,
  ) => Promise<void>;
}

const AnalysisContext = createContext<AnalysisContextValue | null>(null);

function loadSelection(): HouseCard[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as HouseCard[]) : [];
  } catch {
    return [];
  }
}

export function AnalysisProvider({ children }: { children: ReactNode }) {
  const [selection, setSelection] = useState<HouseCard[]>(loadSelection);
  const [runResult, setRunResult] = useState<HouseAnalysisSummary[] | null>(null);

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(selection));
  }, [selection]);

  const addHouse = useCallback((house: HouseCard) => {
    setSelection((sel) => (sel.some((h) => h.house_id === house.house_id) ? sel : [...sel, house]));
  }, []);

  const removeHouse = useCallback((houseId: string) => {
    setSelection((sel) => sel.filter((h) => h.house_id !== houseId));
  }, []);

  const isSelected = useCallback(
    (houseId: string) => selection.some((h) => h.house_id === houseId),
    [selection],
  );

  const clearSelection = useCallback(() => setSelection([]), []);

  const runAnalysis = useCallback(
    async (
      models: DetectionModelInfo[],
      conf: number,
      onProgress: (p: AnalysisProgress) => void,
    ) => {
      const houses = selection;
      const total = houses.length;
      const summaries: HouseAnalysisSummary[] = [];

      for (let i = 0; i < total; i++) {
        const house = houses[i];
        onProgress({ done: i, total, label: house.title });

        try {
          const detail = await fetchHouseDetail(house.house_id);

          // 保留每張照片的檢測結果（含尺寸與各模型框），供彙總與 hover 預覽使用。
          const perImage: {
            url: string;
            width: number;
            height: number;
            detectionsByModel: Record<string, DetectionBox[]>;
          }[] = [];

          for (const image of detail.images) {
            const detByModel: Record<string, DetectionBox[]> = {};
            let width = 0;
            let height = 0;

            await Promise.allSettled(
              models.map(async (m) => {
                const res = await analyzeImage({
                  house_id: house.house_id,
                  sort_order: image.sort_order,
                  model_id: m.id,
                  conf,
                });
                detByModel[m.id] = res.detections;
                if (width === 0) {
                  width = res.image_width;
                  height = res.image_height;
                }
              }),
            );

            perImage.push({
              url: image.url,
              width,
              height,
              detectionsByModel: detByModel,
            });
          }

          summaries.push({
            house,
            imageCount: detail.images.length,
            models: models.map((m) => ({ id: m.id, label: m.label })),
            rows: summarize(perImage, models.map((m) => m.id)),
          });
        } catch (e) {
          console.error(`分析 ${house.house_id} 失敗：`, e);
          // 略過失敗的房子，繼續分析其餘。
        }
      }

      onProgress({ done: total, total, label: "" });
      setRunResult(summaries);
    },
    [selection],
  );

  return (
    <AnalysisContext.Provider
      value={{
        selection,
        addHouse,
        removeHouse,
        isSelected,
        clearSelection,
        runResult,
        runAnalysis,
      }}
    >
      {children}
    </AnalysisContext.Provider>
  );
}

/** 把某房子所有照片 × 所有模型的偵測，彙總成「類別 × 模型」最高置信度矩陣，
 *  並為每個類別挑出「全房最高置信度」所在照片作為 hover 預覽。 */
function summarize(
  images: {
    url: string;
    width: number;
    height: number;
    detectionsByModel: Record<string, DetectionBox[]>;
  }[],
  modelIds: string[],
): SummaryRow[] {
  const labelMap = new Map<string, string>(); // label_en -> label
  for (const img of images) {
    for (const id of modelIds) {
      for (const d of img.detectionsByModel[id] ?? []) {
        if (!labelMap.has(d.label_en)) labelMap.set(d.label_en, d.label);
      }
    }
  }

  const rows = [...labelMap.entries()].map(([en, label]) => {
    const confidences: Record<string, number | null> = {};
    let overallMax = 0;
    let bestImage: (typeof images)[number] | null = null;
    let bestConf = -1;

    for (const img of images) {
      for (const id of modelIds) {
        for (const d of img.detectionsByModel[id] ?? []) {
          if (d.label_en !== en) continue;
          if (confidences[id] == null || d.confidence > confidences[id]!) {
            confidences[id] = d.confidence;
          }
          if (d.confidence > bestConf) {
            bestConf = d.confidence;
            bestImage = img;
          }
        }
      }
    }

    for (const id of modelIds) {
      const c = confidences[id];
      if (c != null && c > overallMax) overallMax = c;
    }

    // 代表照片：每模型各取該類別最高置信度的一個框。
    const boxes = bestImage
      ? modelIds.flatMap((id) => {
          let box: number[] | null = null;
          let boxConf = -1;
          for (const d of bestImage!.detectionsByModel[id] ?? []) {
            if (d.label_en === en && d.confidence > boxConf) {
              boxConf = d.confidence;
              box = d.box;
            }
          }
          return box ? [{ modelId: id, box }] : [];
        })
      : [];

    const preview = bestImage
      ? {
          imageUrl: bestImage.url,
          imageWidth: bestImage.width,
          imageHeight: bestImage.height,
          boxes,
        }
      : null;

    return { labelEn: en, label, confidences, overallMax, preview };
  });

  rows.sort((a, b) => b.overallMax - a.overallMax);
  return rows.map(({ labelEn, label, confidences, preview }) => ({
    labelEn,
    label,
    confidences,
    preview,
  }));
}

export function useAnalysis(): AnalysisContextValue {
  const ctx = useContext(AnalysisContext);
  if (!ctx) throw new Error("useAnalysis 必須在 AnalysisProvider 內使用");
  return ctx;
}

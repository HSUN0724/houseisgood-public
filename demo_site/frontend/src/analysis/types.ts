import type { HouseCard } from "../api/types";

/** hover 預覽的單一框（某模型在代表照片上、該類別的框）。 */
export interface PreviewBox {
  modelId: string;
  box: number[]; // [x1, y1, x2, y2] 原圖像素座標
}

/** 類別的代表照片（全房最高置信度那次檢測所在照片）+ 各模型框。 */
export interface SummaryPreview {
  imageUrl: string;
  imageWidth: number;
  imageHeight: number;
  boxes: PreviewBox[];
}

/** 彙總矩陣的一列：某類別在各模型的最高置信度。 */
export interface SummaryRow {
  labelEn: string;
  label: string;
  confidences: Record<string, number | null>; // modelId -> 最高置信度(0–1) 或 null
  preview: SummaryPreview | null;
}

/** 一間房「全部照片」的彙總分析結果。 */
export interface HouseAnalysisSummary {
  house: HouseCard;
  imageCount: number;
  models: { id: string; label: string }[];
  rows: SummaryRow[];
}

/** 批量分析進度。 */
export interface AnalysisProgress {
  done: number;
  total: number;
  label: string;
}

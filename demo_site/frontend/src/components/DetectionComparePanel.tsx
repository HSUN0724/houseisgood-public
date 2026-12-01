import { useEffect, useRef } from "react";
import type { AnalyzeResponse, DetectionModelInfo } from "../api/detection";
import { MODEL_COLORS } from "../detectionColors";
import styles from "./DetectionComparePanel.module.css";

interface Props {
  models: DetectionModelInfo[];
  selected: string[];
  conf: number;
  results: Record<string, AnalyzeResponse | null>;
  errors: Record<string, string | null>;
  pending: string[];
  hidden: string[];
  hovered: { modelId: string; labelEn: string } | null;
  excludedLabels: string[];
  onToggleModel: (id: string) => void;
  onConfChange: (conf: number) => void;
  onAnalyze: () => void;
  onToggleVisibility: (id: string) => void;
  onToggleLabel: (labelEn: string) => void;
  onSetExcludedLabels: (labels: string[]) => void;
  onHover: (h: { modelId: string; labelEn: string } | null) => void;
  onClear: () => void;
}

/** 某模型下某類別的最高置信度（0–1），無則 null。 */
function maxConfidence(result: AnalyzeResponse | null, labelEn: string): number | null {
  if (!result) return null;
  let max: number | null = null;
  for (const d of result.detections) {
    if (d.label_en === labelEn && (max === null || d.confidence > max)) {
      max = d.confidence;
    }
  }
  return max;
}

export default function DetectionComparePanel({
  models,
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
  const available = models.filter((m) => m.available);
  const analyzing = pending.length > 0;
  const hasResult = Object.values(results).some((r) => r != null);

  // 有結果的模型（作為矩陣列）。
  const resultModels = available.filter((m) => results[m.id] != null);

  // 類別聯集（label_en → 顯示中文 label），供矩陣列。
  const labelMap = new Map<string, string>();
  for (const m of resultModels) {
    for (const d of results[m.id]!.detections) {
      if (!labelMap.has(d.label_en)) labelMap.set(d.label_en, d.label);
    }
  }

  // 每類別跨模型最高置信度，用於排序。
  const rows = [...labelMap.entries()]
    .map(([en, label]) => {
      let max = 0;
      for (const m of resultModels) {
        const c = maxConfidence(results[m.id], en);
        if (c != null && c > max) max = c;
      }
      return { en, label, max };
    })
    .sort((a, b) => b.max - a.max);

  // 全選 checkbox 的三態。
  const allEn = rows.map((r) => r.en);
  const allIncluded = allEn.length > 0 && excludedLabels.length === 0;
  const allExcluded = allEn.length > 0 && excludedLabels.length === allEn.length;
  const allRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (allRef.current) {
      allRef.current.indeterminate = !allIncluded && !allExcluded;
    }
  }, [allIncluded, allExcluded]);

  return (
    <div className={styles.panel}>
      <div className={styles.sectionTitle}>分析範圍</div>
      <div className={styles.modelList}>
        {available.length === 0 && <div className={styles.none}>（無可用模型）</div>}
        {available.map((m, i) => {
          const checked = selected.includes(m.id);
          const color = MODEL_COLORS[i % MODEL_COLORS.length];
          return (
            <label key={m.id} className={styles.modelItem}>
              <input
                type="checkbox"
                checked={checked}
                onChange={() => onToggleModel(m.id)}
              />
              <span className={styles.dot} style={{ background: color }} />
              <span className={styles.modelLabel}>{m.label}</span>
            </label>
          );
        })}
      </div>

      <label className={styles.field}>
        <span>信心門檻：{conf.toFixed(2)}</span>
        <input
          type="range"
          min={0.05}
          max={0.95}
          step={0.05}
          value={conf}
          onChange={(e) => onConfChange(Number(e.target.value))}
        />
      </label>

      <div className={styles.actions}>
        <button
          className={styles.analyzeBtn}
          onClick={onAnalyze}
          disabled={analyzing || selected.length === 0}
        >
          {analyzing
            ? `分析中 ${Object.values(results).filter((r) => r != null).length}/${selected.length}…`
            : `分析${selected.length > 0 ? `（${selected.length} 個模型）` : ""}`}
        </button>
        {hasResult && (
          <button className={styles.clearBtn} onClick={onClear}>
            清除
          </button>
        )}
      </div>

      {resultModels.length === 0 ? (
        analyzing ? (
          <div className={styles.empty}>分析中…</div>
        ) : null
      ) : (
        <div className={styles.scroller}>
          <table className={styles.matrix}>
          <thead>
            <tr>
              <th className={styles.rowHead}>
                <label className={styles.rowCheck}>
                  <input
                    ref={allRef}
                    type="checkbox"
                    checked={allIncluded}
                    onChange={() => {
                      if (allIncluded) onSetExcludedLabels(allEn);
                      else onSetExcludedLabels([]);
                    }}
                    title={allIncluded ? "取消全選" : "全選"}
                  />
                  <span>物件</span>
                </label>
              </th>
              {resultModels.map((m, i) => {
                const color = MODEL_COLORS[i % MODEL_COLORS.length];
                const off = hidden.includes(m.id);
                return (
                  <th key={m.id}>
                    <label
                      className={styles.colHead}
                      title={`${m.label}（${off ? "顯示" : "隱藏"}框線）`}
                    >
                      <input
                        type="checkbox"
                        checked={!off}
                        onChange={() => onToggleVisibility(m.id)}
                      />
                      <span className={styles.dot} style={{ background: color }} />
                      {m.id.replace(/^yolo26/, "")}
                    </label>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const excluded = excludedLabels.includes(r.en);
              return (
                <tr key={r.en} className={excluded ? styles.rowExcluded : ""}>
                  <td className={styles.rowHead}>
                    <label className={styles.rowCheck}>
                      <input
                        type="checkbox"
                        checked={!excluded}
                        onChange={() => onToggleLabel(r.en)}
                      />
                      <span>{r.label}</span>
                    </label>
                  </td>
                  {resultModels.map((m) => {
                    const c = maxConfidence(results[m.id], r.en);
                    const off = hidden.includes(m.id);
                    const active =
                      hovered !== null &&
                      hovered.modelId === m.id &&
                      hovered.labelEn === r.en;
                    return (
                      <td
                        key={m.id}
                        className={`${styles.cell} ${off ? styles.cellOff : ""} ${
                          active ? styles.cellActive : ""
                        }`}
                        onMouseEnter={() => onHover({ modelId: m.id, labelEn: r.en })}
                        onMouseLeave={() => onHover(null)}
                      >
                        {c != null ? `${Math.round(c * 100)}%` : ""}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
          <tfoot>
            <tr>
              <td className={styles.rowHead}>物件數</td>
              {resultModels.map((m) => (
                <td
                  key={m.id}
                  className={`${styles.statCell} ${
                    hidden.includes(m.id) ? styles.cellOff : ""
                  }`}
                >
                  {results[m.id]!.detections.length}
                </td>
              ))}
            </tr>
            <tr>
              <td className={styles.rowHead}>耗時(ms)</td>
              {resultModels.map((m) => (
                <td
                  key={m.id}
                  className={`${styles.statCell} ${
                    hidden.includes(m.id) ? styles.cellOff : ""
                  }`}
                >
                  {results[m.id]!.inference_ms.toFixed(0)}
                </td>
              ))}
            </tr>
          </tfoot>
          </table>
        </div>
      )}

      {errors &&
        Object.entries(errors).map(
          ([id, msg]) =>
            msg && (
              <div key={id} className={styles.error}>
                {id}：{msg}
              </div>
            ),
        )}
    </div>
  );
}

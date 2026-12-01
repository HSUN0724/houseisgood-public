import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { fetchDetectionModels } from "../api/detection";
import type { DetectionModelsResponse } from "../api/detection";
import { MODEL_COLORS } from "../detectionColors";
import { useAnalysis } from "../analysis/AnalysisContext";
import type { AnalysisProgress } from "../analysis/types";
import styles from "./AnalysisTray.module.css";

const PLACEHOLDER =
  "data:image/svg+xml;utf8," +
  encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" width="210" height="158"><rect width="100%" height="100%" fill="#e3e6ea"/></svg>',
  );

export default function AnalysisTray() {
  const { selection, removeHouse, clearSelection, runAnalysis } = useAnalysis();
  const navigate = useNavigate();

  const [open, setOpen] = useState(false);
  const [models, setModels] = useState<DetectionModelsResponse | null>(null);
  const [selectedModels, setSelectedModels] = useState<string[]>([]);
  const [conf, setConf] = useState(0.25);
  const [running, setRunning] = useState(false);
  const [progress, setProgress] = useState<AnalysisProgress | null>(null);

  // 首次開啟面板時載入可用模型；不預設勾選，由使用者自行選擇。
  useEffect(() => {
    if (!open || models) return;
    fetchDetectionModels()
      .then((m) => setModels(m))
      .catch(() => setModels({ available: false, reason: "", models: [] }));
  }, [open, models]);

  const available = (models?.models ?? []).filter((m) => m.available);
  const selectedModelInfos = available.filter((m) => selectedModels.includes(m.id));

  const handleRun = async () => {
    if (selection.length === 0 || selectedModelInfos.length === 0) return;
    setRunning(true);
    setProgress({ done: 0, total: selection.length, label: "" });
    try {
      await runAnalysis(selectedModelInfos, conf, setProgress);
      setOpen(false);
      navigate("/analysis");
    } finally {
      setRunning(false);
      setProgress(null);
    }
  };

  return (
    <>
      <button className={styles.fab} onClick={() => setOpen((o) => !o)}>
        🧺 分析籃 ({selection.length})
      </button>

      {open && (
        <div className={styles.panel}>
          <div className={styles.head}>
            <span className={styles.title}>分析籃</span>
            <div className={styles.headActions}>
              {selection.length > 0 && (
                <button className={styles.clear} onClick={clearSelection}>
                  清除
                </button>
              )}
              <button className={styles.close} onClick={() => setOpen(false)}>
                ✕
              </button>
            </div>
          </div>

          {selection.length === 0 ? (
            <div className={styles.empty}>尚未加入任何房子。到房子詳情頁點「加入分析」。</div>
          ) : (
            <ul className={styles.list}>
              {selection.map((h) => (
                <li key={h.house_id} className={styles.item}>
                  <img
                    className={styles.thumb}
                    src={h.cover_image_url ?? PLACEHOLDER}
                    alt=""
                  />
                  <div className={styles.itemInfo}>
                    <div className={styles.itemTitle}>{h.title}</div>
                    <div className={styles.itemMeta}>
                      {h.rent.toLocaleString()} 元/月
                    </div>
                  </div>
                  <button
                    className={styles.remove}
                    onClick={() => removeHouse(h.house_id)}
                    title="移出分析籃"
                  >
                    ✕
                  </button>
                </li>
              ))}
            </ul>
          )}

          {selection.length > 0 && (
            <>
              <div className={styles.sectionTitle}>模型</div>
              <div className={styles.modelList}>
                {available.map((m, i) => {
                  const checked = selectedModels.includes(m.id);
                  return (
                    <label key={m.id} className={styles.modelItem}>
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setSelectedModels((sel) =>
                            sel.includes(m.id)
                              ? sel.filter((x) => x !== m.id)
                              : [...sel, m.id],
                          )
                        }
                      />
                      <span
                        className={styles.dot}
                        style={{ background: MODEL_COLORS[i % MODEL_COLORS.length] }}
                      />
                      {m.label}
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
                  onChange={(e) => setConf(Number(e.target.value))}
                />
              </label>

              {running && progress && (
                <div className={styles.progress}>
                  <div className={styles.progressText}>
                    分析中 {progress.done}/{progress.total}
                    {progress.label ? `：${progress.label}` : ""}
                  </div>
                  <div className={styles.progressBar}>
                    <div
                      className={styles.progressFill}
                      style={{
                        width: `${progress.total ? (progress.done / progress.total) * 100 : 0}%`,
                      }}
                    />
                  </div>
                </div>
              )}

              <button
                className={styles.runBtn}
                onClick={handleRun}
                disabled={running || selectedModelInfos.length === 0}
              >
                {running ? "分析中…" : "開始分析"}
              </button>
            </>
          )}
        </div>
      )}
    </>
  );
}

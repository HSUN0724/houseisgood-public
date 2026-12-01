import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { fetchHouseDetail } from "../api/client";
import { analyzeImage, fetchDetectionModels } from "../api/detection";
import type { AnalyzeResponse, DetectionModelsResponse } from "../api/detection";
import type { HouseCard } from "../api/types";
import { useFetch } from "../hooks/useFetch";
import { useAnalysis } from "../analysis/AnalysisContext";
import StateView from "../components/StateView";
import ImageGallery from "../components/ImageGallery";
import ImageLightbox from "../components/ImageLightbox";
import styles from "./HouseDetailPage.module.css";

export default function HouseDetailPage() {
  const { houseId = "" } = useParams();
  const state = useFetch((signal) => fetchHouseDetail(houseId, signal), [houseId]);
  const { isSelected, addHouse, removeHouse } = useAnalysis();

  const [index, setIndex] = useState(0);
  const [lightboxOpen, setLightboxOpen] = useState(false);

  // 偵測（僅在燈箱內使用）。
  const [models, setModels] = useState<DetectionModelsResponse | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [conf, setConf] = useState(0.25);
  const [results, setResults] = useState<Record<string, AnalyzeResponse | null>>({});
  const [errors, setErrors] = useState<Record<string, string | null>>({});
  const [pending, setPending] = useState<string[]>([]);
  const [hidden, setHidden] = useState<string[]>([]);
  const [excludedLabels, setExcludedLabels] = useState<string[]>([]);
  const [hovered, setHovered] = useState<{ modelId: string; labelEn: string } | null>(null);
  const [analyzedConf, setAnalyzedConf] = useState(0.25);

  // 偵測模型清單只載入一次；不預設勾選，由使用者自行選擇。
  useEffect(() => {
    let active = true;
    fetchDetectionModels()
      .then((m) => {
        if (!active) return;
        setModels(m);
      })
      .catch(() => {
        if (active) setModels({ available: false, reason: "偵測功能不可用", models: [] });
      });
    return () => {
      active = false;
    };
  }, []);

  // 切換房源時重置。
  useEffect(() => {
    setIndex(0);
    setResults({});
    setErrors({});
    setHovered(null);
    setLightboxOpen(false);
  }, [houseId]);

  const images = state.data?.images ?? [];

  const handleIndexChange = useCallback((i: number) => {
    setIndex(i);
    // 換圖時清空該張的偵測結果。
    setResults({});
    setErrors({});
    setHovered(null);
    setPending([]);
    setExcludedLabels([]);
  }, []);

  const analyzeSelected = useCallback(async () => {
    const sortOrder = images[index]?.sort_order;
    if (sortOrder === undefined) return;

    // 門檻改變視為結果過期，全量重跑。
    const stale = conf !== analyzedConf;
    const targets = selected.filter(
      (id) => !pending.includes(id) && (stale || !results[id]),
    );
    if (targets.length === 0 && !stale) return;

    setPending((p) => [...p, ...targets]);
    if (stale) {
      setResults({});
      setErrors({});
      setAnalyzedConf(conf);
    }

    await Promise.allSettled(
      targets.map(async (modelId) => {
        try {
          const res = await analyzeImage({
            house_id: houseId,
            sort_order: sortOrder,
            model_id: modelId,
            conf,
          });
          setResults((r) => ({ ...r, [modelId]: res }));
        } catch (e) {
          setErrors((er) => ({
            ...er,
            [modelId]: e instanceof Error ? e.message : "分析失敗",
          }));
        } finally {
          setPending((p) => p.filter((id) => id !== modelId));
        }
      }),
    );
  }, [images, index, houseId, selected, pending, results, conf, analyzedConf]);

  const toggleModel = (id: string) => {
    // 只改變勾選；保留已分析結果，取消再勾選時直接顯示快取。
    setSelected((sel) => (sel.includes(id) ? sel.filter((x) => x !== id) : [...sel, id]));
  };

  const clearResults = () => {
    setResults({});
    setErrors({});
    setHovered(null);
  };

  const toggleVisibility = (id: string) => {
    setHidden((h) => (h.includes(id) ? h.filter((x) => x !== id) : [...h, id]));
  };

  const toggleLabel = (labelEn: string) => {
    setExcludedLabels((els) =>
      els.includes(labelEn) ? els.filter((x) => x !== labelEn) : [...els, labelEn],
    );
  };

  const selectedForAnalysis = state.data ? isSelected(state.data.house_id) : false;

  const toggleAddToAnalysis = () => {
    if (!state.data) return;
    if (selectedForAnalysis) {
      removeHouse(state.data.house_id);
    } else {
      const card: HouseCard = {
        house_id: state.data.house_id,
        title: state.data.title,
        rent: state.data.rent,
        pattern_text: state.data.pattern_text,
        sqm_text: state.data.sqm_text,
        full_address: state.data.full_address,
        district: null,
        cover_image_url: state.data.images[0]?.thumbnail_url ?? null,
      };
      addHouse(card);
    }
  };

  return (
    <StateView loading={state.loading} error={state.error}>
      {state.data && (
        <div>
          <div className={styles.topBar}>
            <Link to="/" className={styles.back}>
              ← 返回列表
            </Link>
            <button
              className={`${styles.addBtn} ${selectedForAnalysis ? styles.added : ""}`}
              onClick={toggleAddToAnalysis}
            >
              {selectedForAnalysis ? "✓ 已加入分析" : "+ 加入分析"}
            </button>
          </div>

          <div className={styles.layout}>
            <div className={styles.gallery}>
              <ImageGallery
                images={state.data.images}
                index={index}
                onIndexChange={handleIndexChange}
                onImageClick={
                  images.length > 0 ? () => setLightboxOpen(true) : undefined
                }
              />
            </div>

            <div className={styles.info}>
              <h1 className={styles.title}>{state.data.title}</h1>
              <div className={styles.rent}>
                {state.data.rent.toLocaleString()} 元/月
              </div>

              <dl className={styles.fields}>
                <div className={styles.row}>
                  <dt>格局</dt>
                  <dd>{state.data.pattern_text}</dd>
                </div>
                <div className={styles.row}>
                  <dt>坪數</dt>
                  <dd>{state.data.sqm_text}</dd>
                </div>
                <div className={styles.row}>
                  <dt>樓層</dt>
                  <dd>{state.data.floor_text}</dd>
                </div>
                <div className={styles.row}>
                  <dt>地址</dt>
                  <dd>{state.data.full_address}</dd>
                </div>
                <div className={styles.row}>
                  <dt>寵物</dt>
                  <dd>{state.data.pet_text}</dd>
                </div>
                <div className={styles.row}>
                  <dt>開伙</dt>
                  <dd>{state.data.cook_text}</dd>
                </div>
                <div className={styles.row}>
                  <dt>租期</dt>
                  <dd>{state.data.rental_period}</dd>
                </div>
                {state.data.identity_text && (
                  <div className={styles.row}>
                    <dt>對象</dt>
                    <dd>{state.data.identity_text}</dd>
                  </div>
                )}
                <div className={styles.row}>
                  <dt>刊登</dt>
                  <dd>{state.data.upload_text}</dd>
                </div>
              </dl>

              <div className={styles.desc}>
                <h2>房屋描述</h2>
                <p>{state.data.description}</p>
              </div>
            </div>
          </div>

          {lightboxOpen && images.length > 0 && (
            <ImageLightbox
              images={images}
              index={index}
              onIndexChange={handleIndexChange}
              onClose={() => setLightboxOpen(false)}
              models={models?.models ?? []}
              available={models?.available !== false}
              selected={selected}
              conf={conf}
              results={results}
              errors={errors}
              pending={pending}
              hidden={hidden}
              hovered={hovered}
              excludedLabels={excludedLabels}
              onToggleModel={toggleModel}
              onConfChange={setConf}
              onAnalyze={analyzeSelected}
              onToggleVisibility={toggleVisibility}
              onToggleLabel={toggleLabel}
              onSetExcludedLabels={setExcludedLabels}
              onHover={setHovered}
              onClear={clearResults}
            />
          )}
        </div>
      )}
    </StateView>
  );
}

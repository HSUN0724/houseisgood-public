import { useState } from "react";
import { Link } from "react-router-dom";
import { useAnalysis } from "../analysis/AnalysisContext";
import type { HouseAnalysisSummary } from "../analysis/types";
import SummaryMatrix from "../components/SummaryMatrix";
import styles from "./AnalysisResultsPage.module.css";

const PLACEHOLDER =
  "data:image/svg+xml;utf8," +
  encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" width="210" height="158"><rect width="100%" height="100%" fill="#e3e6ea"/></svg>',
  );

function HouseResultCard({ summary }: { summary: HouseAnalysisSummary }) {
  const [collapsed, setCollapsed] = useState(false);
  const h = summary.house;

  return (
    <div className={styles.card}>
      <div className={styles.cardHead} onClick={() => setCollapsed((c) => !c)}>
        <img className={styles.cover} src={h.cover_image_url ?? PLACEHOLDER} alt="" />
        <div className={styles.cardInfo}>
          <Link
            to={`/houses/${h.house_id}`}
            className={styles.title}
            onClick={(e) => e.stopPropagation()}
          >
            {h.title}
          </Link>
          <div className={styles.meta}>
            {h.house_id}・{h.rent.toLocaleString()} 元/月・{summary.imageCount} 張照片
          </div>
        </div>
        <span className={styles.toggle}>{collapsed ? "▸" : "▾"}</span>
      </div>

      {!collapsed && <SummaryMatrix summary={summary} />}
    </div>
  );
}

export default function AnalysisResultsPage() {
  const { runResult } = useAnalysis();

  if (!runResult || runResult.length === 0) {
    return (
      <div className={styles.emptyState}>
        尚無分析結果。請先加入房子並點「開始分析」。
      </div>
    );
  }

  return (
    <div>
      <h1 className={styles.pageTitle}>分析結果（{runResult.length} 間房子）</h1>
      <div className={styles.cards}>
        {runResult.map((s) => (
          <HouseResultCard key={s.house.house_id} summary={s} />
        ))}
      </div>
    </div>
  );
}

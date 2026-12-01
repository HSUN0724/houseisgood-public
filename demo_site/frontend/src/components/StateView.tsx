import type { ReactNode } from "react";
import styles from "./StateView.module.css";

interface Props {
  loading: boolean;
  error: string | null;
  children: ReactNode;
}

/** 統一處理 loading / error / 正常三態的容器。 */
export default function StateView({ loading, error, children }: Props) {
  if (loading) {
    return <div className={styles.center}>載入中…</div>;
  }
  if (error) {
    return <div className={styles.center}>{error}</div>;
  }
  return <>{children}</>;
}

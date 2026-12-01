import styles from "./Pagination.module.css";

interface Props {
  page: number;
  pageCount: number;
  total: number;
  onChange: (page: number) => void;
}

export default function Pagination({ page, pageCount, total, onChange }: Props) {
  if (pageCount <= 1) {
    return <div className={styles.bar}>共 {total} 筆</div>;
  }

  const go = (p: number) => {
    if (p >= 1 && p <= pageCount && p !== page) onChange(p);
  };

  return (
    <div className={styles.bar}>
      <button disabled={page <= 1} onClick={() => go(page - 1)}>
        上一頁
      </button>
      <span className={styles.info}>
        {page} / {pageCount}（共 {total} 筆）
      </span>
      <button disabled={page >= pageCount} onClick={() => go(page + 1)}>
        下一頁
      </button>
    </div>
  );
}

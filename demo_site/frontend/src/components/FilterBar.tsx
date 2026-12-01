import type { CountingOption } from "../api/types";
import type { SortBy } from "../api/types";
import styles from "./FilterBar.module.css";

const SORT_OPTIONS: { value: SortBy; label: string }[] = [
  { value: "newest", label: "最新上架" },
  { value: "rent_asc", label: "租金由低到高" },
  { value: "rent_desc", label: "租金由高到低" },
];

interface Props {
  district: string;
  rentMin: string;
  rentMax: string;
  mrt: string;
  sort: SortBy;
  districts: CountingOption[];
  mrtBuckets: CountingOption[];
  onChange: (name: string, value: string) => void;
}

export default function FilterBar({
  district,
  rentMin,
  rentMax,
  mrt,
  sort,
  districts,
  mrtBuckets,
  onChange,
}: Props) {
  return (
    <div className={styles.bar}>
      <label className={styles.field}>
        <span>行政區</span>
        <select value={district} onChange={(e) => onChange("district", e.target.value)}>
          <option value="">全部</option>
          {districts.map((d) => (
            <option key={d.value} value={d.value}>
              {d.value}（{d.count}）
            </option>
          ))}
        </select>
      </label>

      <label className={styles.field}>
        <span>租金</span>
        <div className={styles.rentRange}>
          <input
            type="number"
            placeholder="最低"
            value={rentMin}
            onChange={(e) => onChange("rentMin", e.target.value)}
          />
          <span className={styles.dash}>–</span>
          <input
            type="number"
            placeholder="最高"
            value={rentMax}
            onChange={(e) => onChange("rentMax", e.target.value)}
          />
        </div>
      </label>

      <label className={styles.field}>
        <span>捷運距離</span>
        <select value={mrt} onChange={(e) => onChange("mrt", e.target.value)}>
          <option value="">全部</option>
          {mrtBuckets.map((b) => (
            <option key={b.value} value={b.value}>
              {b.value}（{b.count}）
            </option>
          ))}
        </select>
      </label>

      <label className={styles.field}>
        <span>排序</span>
        <select value={sort} onChange={(e) => onChange("sort", e.target.value)}>
          {SORT_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}

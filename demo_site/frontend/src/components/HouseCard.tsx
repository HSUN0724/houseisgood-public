import { useState } from "react";
import { Link } from "react-router-dom";
import type { HouseCard } from "../api/types";
import styles from "./HouseCard.module.css";

const PLACEHOLDER = "data:image/svg+xml;utf8," + encodeURIComponent(
  '<svg xmlns="http://www.w3.org/2000/svg" width="210" height="158"><rect width="100%" height="100%" fill="#e3e6ea"/><text x="50%" y="50%" fill="#9aa1aa" font-size="14" text-anchor="middle" dominant-baseline="middle">無圖片</text></svg>',
);

export default function HouseCard({ house }: { house: HouseCard }) {
  const [broken, setBroken] = useState(false);

  const handleError = () => setBroken(true);
  const src = house.cover_image_url && !broken ? house.cover_image_url : PLACEHOLDER;

  return (
    <Link to={`/houses/${house.house_id}`} className={styles.card}>
      <div className={styles.imageWrap}>
        <img
          className={styles.image}
          src={src}
          alt={house.title}
          loading="lazy"
          onError={handleError}
        />
        <span className={styles.rent}>{house.rent.toLocaleString()} 元/月</span>
      </div>
      <div className={styles.body}>
        <h3 className={styles.title}>{house.title}</h3>
        <div className={styles.meta}>
          <span>{house.pattern_text}</span>
          <span>{house.sqm_text}</span>
        </div>
        <div className={styles.address}>
          {house.district && <span className={styles.district}>{house.district}</span>}
          {house.full_address}
        </div>
      </div>
    </Link>
  );
}

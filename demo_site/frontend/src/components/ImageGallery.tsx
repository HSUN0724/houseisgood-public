import type { HouseImage } from "../api/types";
import styles from "./ImageGallery.module.css";

interface Props {
  images: HouseImage[];
  index: number;
  onIndexChange: (index: number) => void;
  onImageClick?: () => void;
}

export default function ImageGallery({
  images,
  index,
  onIndexChange,
  onImageClick,
}: Props) {
  if (images.length === 0) {
    return <div className={styles.empty}>暫無圖片</div>;
  }

  const current = images[index];

  return (
    <div className={styles.gallery}>
      <div
        className={`${styles.main} ${onImageClick ? styles.clickable : ""}`}
        onClick={onImageClick}
        title={onImageClick ? "點擊放大／分析" : undefined}
      >
        <img src={current.url} alt={`圖片 ${index + 1}`} />
        {onImageClick && <div className={styles.expandBadge}>⤢ 放大／分析</div>}
        {images.length > 1 && (
          <>
            <button
              className={`${styles.nav} ${styles.prev}`}
              onClick={(e) => {
                e.stopPropagation();
                onIndexChange((index - 1 + images.length) % images.length);
              }}
            >
              ‹
            </button>
            <button
              className={`${styles.nav} ${styles.next}`}
              onClick={(e) => {
                e.stopPropagation();
                onIndexChange((index + 1) % images.length);
              }}
            >
              ›
            </button>
          </>
        )}
      </div>
      <div className={styles.thumbs}>
        {images.map((img, i) => (
          <button
            key={`${img.sort_order}-${i}`}
            className={`${styles.thumb} ${i === index ? styles.active : ""}`}
            onClick={() => onIndexChange(i)}
          >
            <img src={img.thumbnail_url} alt="" loading="lazy" />
          </button>
        ))}
      </div>
    </div>
  );
}

import styles from "./CatLoader.module.css";

type CatLoaderProps = {
  /** 主要文字 */
  label?: string;
  /** 下方小字 */
  hint?: string;
  /** true：蓋滿整個畫面（用在 SiteLoader 的首次載入）；false：放在區塊裡 */
  fullScreen?: boolean;
};

/**
 * WOW 挖屋 品牌載入畫面：小助手在小鎮小路上散步。
 * 貓咪是品牌提供的 8 格走路原畫，已去背、統一大小並以頭部和地面對齊
 * （public/brand/walk/cat-walk.webp），逐格播放；
 * 地面以貓咪腳步的速度往後捲動，樹和雲用較慢的速度做出景深。
 * 純 CSS 動畫，不需要 "use client"，可直接放在 Server Component，
 * 由 SiteLoader 負責計時、淡出與鎖捲動。
 */
export default function CatLoader({
  label = "WOW 小助手正在幫你挖房子",
  hint = "看房不再霧裡看花，馬上就好！",
  fullScreen = false,
}: CatLoaderProps) {
  const rootClass = fullScreen ? `${styles.root} ${styles.fullScreen}` : styles.root;

  return (
    <div className={rootClass} role="status" aria-live="polite">
      <div className={styles.frame}>
        <svg className={styles.scene} viewBox="0 0 800 500" aria-hidden="true">
          <defs>
            <linearGradient id="wowSky" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor="#DCEFEA" />
              <stop offset="0.6" stopColor="#EEF3E2" />
              <stop offset="1" stopColor="#F7EED6" />
            </linearGradient>
            <filter id="wowCatShadowBlur" x="-30%" y="-200%" width="160%" height="500%">
              <feGaussianBlur stdDeviation="7" />
            </filter>
          </defs>

          <rect width={800} height={500} fill="url(#wowSky)" />
          <circle cx={668} cy={84} r={36} fill="#F4B04F" opacity={0.9} />

          {/* 雲（最慢） */}
          <g className={styles.clouds}>
            <Clouds x={0} />
            <Clouds x={800} />
          </g>

          {/* 山坡、樹、小房子（中速） */}
          <g className={styles.hills}>
            <Scenery x={0} />
            <Scenery x={800} />
          </g>

          {/* 地面：草地＋小路，跟腳步同速 */}
          <rect x={0} y={384} width={800} height={116} fill="#EFE2B8" />
          <rect x={0} y={378} width={800} height={12} fill="#9FBF7F" />
          <g className={styles.ground}>
            <g fill="#9FBF7F">
              {Array.from({ length: 22 }, (_, i) => (
                <path key={i} d={`M${i * 40 + 1} 380 L${i * 40 + 5} 368 L${i * 40 + 9} 380 Z M${i * 40 + 13} 380 L${i * 40 + 17} 364 L${i * 40 + 21} 380 Z M${i * 40 + 27} 380 L${i * 40 + 30} 371 L${i * 40 + 33} 380 Z`} />
              ))}
            </g>
            <g fill="#D6BF8A">
              {Array.from({ length: 22 }, (_, i) => (
                <rect key={i} x={i * 40} y={452} width={20} height={4} rx={2} />
              ))}
            </g>
          </g>

          {/* 影子 */}
          <ellipse
            className={styles.shadow}
            cx={404}
            cy={428}
            rx={170}
            ry={13}
            fill="rgba(45, 32, 20, 0.28)"
            filter="url(#wowCatShadowBlur)"
          />

          {/* 小助手：8 格走路原畫，逐格播放 */}
          <svg x={190} y={139} width={420} height={295} viewBox={`0 0 ${FRAME_W} ${FRAME_H}`} overflow="hidden">
            <image
              className={styles.sprite}
              href="/brand/walk/cat-walk.webp"
              x={0}
              y={0}
              width={FRAME_W * FRAMES}
              height={FRAME_H}
              preserveAspectRatio="none"
            />
          </svg>
        </svg>
      </div>

      <p className={styles.label}>
        {label}
        <span className={styles.dots} aria-hidden="true">
          <span>.</span>
          <span>.</span>
          <span>.</span>
        </span>
      </p>
      <p className={styles.hint}>{hint}</p>
    </div>
  );
}

const FRAMES = 8;
const FRAME_W = 526;
const FRAME_H = 370;

/* ───────────── 背景（寬 800，兩份接在一起無縫捲動） ───────────── */

function Clouds({ x }: { x: number }) {
  return (
    <g transform={`translate(${x} 0)`} fill="#CFE7E1">
      <ellipse cx={110} cy={92} rx={68} ry={22} />
      <ellipse cx={150} cy={78} rx={42} ry={26} />
      <ellipse cx={420} cy={58} rx={56} ry={18} />
      <ellipse cx={452} cy={46} rx={34} ry={20} />
      <ellipse cx={700} cy={130} rx={62} ry={20} />
      <ellipse cx={734} cy={118} rx={36} ry={22} />
    </g>
  );
}

function Tree({ x, s = 1, dark }: { x: number; s?: number; dark?: boolean }) {
  const top = dark ? "#5E8B5A" : "#7FA36B";
  const side = dark ? "#4C7A4B" : "#6C9560";
  return (
    <g transform={`translate(${x} ${380 - 120 * s}) scale(${s * 2})`}>
      <rect x={-3} y={38} width={6} height={22} fill="#8A6A4A" />
      <circle cx={0} cy={24} r={18} fill={side} />
      <circle cx={-9} cy={30} r={12} fill={top} />
      <circle cx={8} cy={18} r={12} fill={top} />
    </g>
  );
}

function Scenery({ x }: { x: number }) {
  return (
    <g transform={`translate(${x} 0)`}>
      <path d="M0 380 C140 326 300 334 460 358 C600 380 700 338 800 346 L800 380 Z" fill="#B9D29A" />
      <Tree x={60} s={0.9} dark />
      <Tree x={116} s={0.7} />
      <Tree x={300} s={1} />
      <Tree x={352} s={0.75} dark />

      {/* 小房子（呼應宣傳單底部插畫） */}
      <g transform="translate(500 290) scale(2)">
        <rect x={0} y={16} width={44} height={30} fill="#F6E9CC" stroke="#8A6A4A" strokeWidth={1.5} />
        <path d="M-6 18 L22 0 L50 18 Z" fill="#C4553A" />
        <rect x={6} y={24} width={9} height={8} fill="#6BA9A1" />
        <rect x={29} y={24} width={9} height={8} fill="#6BA9A1" />
        <rect x={18} y={32} width={8} height={14} fill="#8A6A4A" />
      </g>

      <Tree x={636} s={0.85} />
      <Tree x={720} s={1.05} dark />
    </g>
  );
}

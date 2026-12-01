/** 壓縮檔的動畫只負責畫面，不處理帳號、密碼或登入狀態。 */
export interface CatMotion {
  init(canvas: HTMLCanvasElement): Promise<boolean>;
  play(options: { reduced: boolean; onDone: () => void }): void;
  reset(): void;
}

export async function loadCatMotion(): Promise<CatMotion> {
  // 八格圖集動畫使用獨立實例；版本參數避免沿用舊步態的快取。
  const source = "/auth-scene/animation.js?v=walking-speed-20261102";
  const module = await import(/* webpackIgnore: true */ source);
  return module.createCatMotion() as CatMotion;
}

export const SLIDER_MAX = 50000;
export const SLIDER_STEP = 1000;
export const MIN_GAP = 1000;

export type RentPreset = {
  label: string;
  min: number | null;
  max: number | null;
};

export const RENT_PRESETS: RentPreset[] = [
  { label: "1 萬以下", min: null, max: 10000 },
  { label: "1～1.5 萬", min: 10000, max: 15000 },
  { label: "1.5～2 萬", min: 15000, max: 20000 },
  { label: "2～2.5 萬", min: 20000, max: 25000 },
  { label: "2.5～3 萬", min: 25000, max: 30000 },
  { label: "不限", min: null, max: null },
];

/** 空字串代表「不限」，其他一律轉成正整數；無法解析時視為不限。 */
export function rentNumber(value: string): number | null {
  if (value.trim() === "") return null;
  const number = Number(value);
  return Number.isFinite(number) && number >= 0 ? Math.round(number) : null;
}

export function digitsOf(value: string): string {
  return value.replace(/\D/g, "");
}

export function formatAmount(value: string): string {
  const number = rentNumber(value);
  return number === null ? "" : number.toLocaleString("en-US");
}

export function formatRent(min: string, max: string): string {
  const low = rentNumber(min);
  const high = rentNumber(max);
  if (low === null && high === null) return "不限";
  if (low === null) return `${formatAmount(max)} 元以下`;
  if (high === null) return `${formatAmount(min)} 元以上`;
  if (low === high) return `${formatAmount(min)} 元/月`;
  return `${formatAmount(min)}～${formatAmount(max)} 元/月`;
}

/** 收合欄位只改上限：新上限低於「下限 + 1,000」時自動取消下限；清空則保留下限。 */
export function withTypedMax(
  min: string,
  max: string
): { min: string; max: string } {
  const low = rentNumber(min);
  const high = rentNumber(max);
  if (low === null || high === null || high >= low + MIN_GAP) {
    return { min, max };
  }
  return { min: "", max };
}

export function matchedPreset(min: string, max: string): string | null {
  const low = rentNumber(min);
  const high = rentNumber(max);
  return (
    RENT_PRESETS.find(
      (preset) => preset.min === low && preset.max === high
    )?.label ?? null
  );
}

export function rentError(min: string, max: string): string {
  const low = rentNumber(min);
  const high = rentNumber(max);
  if (low === null || high === null) return "";
  if (low > high) return "最低租金不可高於最高租金";
  if (high - low < MIN_GAP) {
    return `最低與最高租金至少差 ${MIN_GAP.toLocaleString("en-US")} 元`;
  }
  return "";
}

/** 滑桿位置只做視覺對齊；超出 50,000 的值貼在端點，實際金額仍以輸入值為準。 */
export function toSlider(value: string, fallback: number): number {
  const number = rentNumber(value);
  if (number === null) return fallback;
  const snapped = Math.round(number / SLIDER_STEP) * SLIDER_STEP;
  return Math.min(SLIDER_MAX, Math.max(0, snapped));
}

export function fromMinSlider(position: number, maxPosition: number): string {
  const next = Math.min(position, maxPosition - MIN_GAP);
  return next <= 0 ? "" : String(next);
}

export function fromMaxSlider(position: number, minPosition: number): string {
  const next = Math.max(position, minPosition + MIN_GAP);
  return next >= SLIDER_MAX ? "" : String(next);
}
